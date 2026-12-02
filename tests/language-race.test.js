require('./setup');

describe('asynchronous language selection', () => {
    let tm;
    let pending;

    beforeAll(() => global.loadPlugin());
    beforeEach(() => {
        tm = new window.TranslationManager();
        tm._isInitialized = true;
        tm._translations.zh = { Level: '等級' };
        tm._applyTranslations = jest.fn();
        tm._refreshAllWindows = jest.fn();
        pending = [];
        jest.spyOn(XMLHttpRequest.prototype, 'send').mockImplementation(function () {
            pending.push(this);
        });
    });
    afterEach(() => jest.restoreAllMocks());

    function complete(index, success = true, payload) {
        const xhr = pending[index];
        xhr.status = success ? 200 : 404;
        xhr.responseText = JSON.stringify(payload === undefined ? { Level: xhr.url } : payload);
        xhr.onload();
    }

    const hookedGlobals = [
        'PluginManager', '$dataSystem', 'TextManager', 'SceneManager', 'ConfigManager',
        'Game_Interpreter', 'Game_Message', 'Window_Message', 'Window_Options',
        'SoundManager', 'DataManager', 'Scene_Base', 'Window_Command'
    ];

    function saveRpgMakerGlobals() {
        const saved = {};
        hookedGlobals.forEach((name) => {
            saved[name] = global[name];
        });
        saved.TranslationManager = window.TranslationManager;
        saved.$translationManager = window.$translationManager;
        return saved;
    }

    function restoreRpgMakerGlobals(saved) {
        hookedGlobals.forEach((name) => {
            global[name] = saved[name];
        });
        window.TranslationManager = saved.TranslationManager;
        window.$translationManager = saved.$translationManager;
    }

    test('the latest uncached selection wins even when responses arrive backwards', () => {
        tm.setLanguage('en');
        tm.setLanguage('ja');
        complete(1);
        complete(0);
        expect(tm.getCurrentLanguage()).toBe('ja');
        expect(tm.translate('Level')).toBe('translations/ja.json');
        expect(tm._refreshAllWindows).toHaveBeenCalledTimes(1);
        expect(tm._translations.en).toBeDefined();
    });

    test('an older completion does not temporarily apply while the latest is pending', () => {
        tm.setLanguage('en');
        tm.setLanguage('ja');
        complete(0);
        expect(tm.getCurrentLanguage()).toBe('zh');
        expect(tm._applyTranslations).not.toHaveBeenCalled();
        complete(1);
        expect(tm.getCurrentLanguage()).toBe('ja');
    });

    test('selecting the current language cancels an outstanding selection', () => {
        tm.setLanguage('en');
        tm.setLanguage('zh');
        complete(0);
        expect(tm.getCurrentLanguage()).toBe('zh');
        expect(tm._refreshAllWindows).not.toHaveBeenCalled();
    });

    test('a cached selection supersedes an outstanding load', () => {
        tm._translations.ja = { Level: 'レベル' };
        tm.setLanguage('en');
        tm.setLanguage('ja');
        complete(0);
        expect(tm.getCurrentLanguage()).toBe('ja');
        expect(tm.translate('Level')).toBe('レベル');
        expect(tm._refreshAllWindows).toHaveBeenCalledTimes(1);
    });

    test('a failed latest selection preserves the active language, not an older request', () => {
        tm.setLanguage('en');
        tm.setLanguage('ja');
        complete(1, false);
        complete(0);
        expect(tm.getCurrentLanguage()).toBe('zh');
        expect(tm._refreshAllWindows).not.toHaveBeenCalled();
    });

    test('a single successful selection still applies and refreshes', () => {
        tm.setLanguage('en');
        complete(0);
        expect(tm.getCurrentLanguage()).toBe('en');
        expect(tm._applyTranslations).toHaveBeenCalledTimes(1);
        expect(tm._refreshAllWindows).toHaveBeenCalledTimes(1);
    });

    test('a failed selection can be retried', () => {
        tm.setLanguage('en');
        complete(0, false);
        tm.setLanguage('en');
        complete(1);
        expect(tm.getCurrentLanguage()).toBe('en');
        expect(tm._refreshAllWindows).toHaveBeenCalledTimes(1);
    });

    test('a second selection of an uncached language joins the in-flight load', () => {
        tm.setLanguage('en');
        tm.setLanguage('en');
        expect(pending).toHaveLength(1);
        expect(tm.getCurrentLanguage()).toBe('zh');
        expect(tm._applyTranslations).not.toHaveBeenCalled();
        expect(tm._refreshAllWindows).not.toHaveBeenCalled();
        complete(0, true, { Level: 'only' });
        expect(tm.getCurrentLanguage()).toBe('en');
        expect(tm.translate('Level')).toBe('only');
        expect(tm._translations.en).toEqual({ Level: 'only' });
        expect(tm._applyTranslations).toHaveBeenCalledTimes(1);
        expect(tm._refreshAllWindows).toHaveBeenCalledTimes(1);
    });

    test('a throwing callback does not change the result seen by joined callers', () => {
        const seen = [];
        const joined = [];
        const logged = jest.spyOn(console, 'error').mockImplementation(() => {});
        const loadLanguage = tm.loadLanguage.bind(tm);
        let wrapJoined = false;
        jest.spyOn(tm, 'loadLanguage').mockImplementation(function (language, callback) {
            if (!wrapJoined) {
                wrapJoined = true;
                return loadLanguage(language, callback);
            }
            return loadLanguage(language, function (success) {
                joined.push(success);
                callback(success);
            });
        });
        tm.loadLanguage('en', function (success) {
            seen.push(success);
            throw new Error('callback failed');
        });
        tm.setLanguage('en');
        expect(pending).toHaveLength(1);
        expect(() => complete(0, true, { Level: 'English Level' })).not.toThrow();
        expect(seen).toEqual([true]);
        expect(joined).toEqual([true]);
        expect(logged).toHaveBeenCalled();
        expect(tm.getCurrentLanguage()).toBe('en');
        expect(tm.translate('Level')).toBe('English Level');
        expect(tm._refreshAllWindows).toHaveBeenCalledTimes(1);
        expect(tm._pendingLanguageLoads.en).toBeUndefined();
    });

    test('open, send, and abort failures clear the pending load so a retry can start', () => {
        const results = [];
        const open = jest.spyOn(XMLHttpRequest.prototype, 'open').mockImplementation(() => {
            throw new Error('bad url');
        });
        tm.loadLanguage('en', (success) => results.push(success));
        expect(results).toEqual([false]);
        expect(tm._pendingLanguageLoads.en).toBeUndefined();
        open.mockRestore();

        XMLHttpRequest.prototype.send.mockImplementationOnce(() => {
            throw new Error('send failed');
        });
        tm.loadLanguage('en', (success) => results.push(success));
        expect(results).toEqual([false, false]);
        expect(tm._pendingLanguageLoads.en).toBeUndefined();

        const seen = [];
        tm.loadLanguage('en', (success) => seen.push(success));
        tm.loadLanguage('en', (success) => seen.push(success));
        expect(pending).toHaveLength(1);
        pending[0].onabort();
        pending[0].onload();
        expect(seen).toEqual([false, false]);
        expect(tm._pendingLanguageLoads.en).toBeUndefined();

        tm.loadLanguage('en', (success) => results.push(success));
        expect(pending).toHaveLength(2);
        expect(pending[1].timeout).toBe(30000);
        pending[1].ontimeout();
        expect(results).toEqual([false, false, false]);
        expect(tm._pendingLanguageLoads.en).toBeUndefined();

        const RealXHR = XMLHttpRequest;
        global.XMLHttpRequest = function XMLHttpRequest() {
            throw new Error('no xhr');
        };
        try {
            tm.loadLanguage('en', (success) => results.push(success));
        } finally {
            global.XMLHttpRequest = RealXHR;
        }
        expect(results).toEqual([false, false, false, false]);
        expect(tm._pendingLanguageLoads.en).toBeUndefined();

        tm.loadLanguage('en', (success) => results.push(success));
        expect(pending).toHaveLength(3);
        complete(2, true, { Level: 'English Level' });
        expect(results).toEqual([false, false, false, false, true]);
        expect(tm._translations.en).toEqual({ Level: 'English Level' });
    });

    test('a language named constructor joins one in-flight load', () => {
        const results = [];
        tm.loadLanguage('constructor', (success) => results.push(success));
        tm.loadLanguage('constructor', (success) => results.push(success));
        expect(pending).toHaveLength(1);
        complete(0, true, { Level: 'built' });
        expect(results).toEqual([true, true]);
        expect(tm._translations['constructor']).toEqual({ Level: 'built' });
        expect(Object.prototype.hasOwnProperty.call(tm._pendingLanguageLoads, 'constructor')).toBe(false);
    });

    test('a non-strict load callback receives the global object as this', () => {
        const box = {};
        global.__loadBox = box;
        const onLoad = new Function(
            'success',
            'global.__loadBox.receiver = this; global.__loadBox.success = success;'
        );
        try {
            tm.loadLanguage('en', onLoad);
            complete(0, true, { Level: 'English Level' });
            expect(box.success).toBe(true);
            expect(box.receiver).toBe(global);
            expect(box.receiver.ConfigManager).toBe(ConfigManager);
        } finally {
            delete global.__loadBox;
        }
    });

    test('an aborted startup load can be retried through initialize', () => {
        const manager = new window.TranslationManager();
        const apply = jest.spyOn(manager, '_applyTranslations').mockImplementation(() => {});
        manager.initialize();
        const startup = pending.filter((xhr) => xhr.url === 'translations/zh.json');
        expect(startup).toHaveLength(1);
        startup[0].onabort();
        expect(manager._isInitialized).toBe(false);
        expect(manager._translations.zh).toBeUndefined();
        expect(manager._pendingLanguageLoads.zh).toBeUndefined();
        expect(apply).not.toHaveBeenCalled();

        manager.initialize();
        const retry = pending.filter((xhr) => xhr.url === 'translations/zh.json');
        expect(retry).toHaveLength(2);
        complete(pending.indexOf(retry[1]), true, { Level: '等級' });
        expect(manager._isInitialized).toBe(true);
        expect(manager._translations.zh).toEqual({ Level: '等級' });
        expect(manager.translate('Level')).toBe('等級');
        expect(apply).toHaveBeenCalledTimes(1);
    });

    test('loading __proto__ stores a dictionary without changing the cache prototype', () => {
        const results = [];
        tm.loadLanguage('__proto__', (success) => results.push(success));
        expect(pending).toHaveLength(1);
        complete(0, true, { Level: 'proto' });
        expect(results).toEqual([true]);
        expect(Object.getPrototypeOf(tm._translations)).toBe(null);
        expect(tm._translations['__proto__']).toEqual({ Level: 'proto' });
        expect(tm._translations.Level).toBeUndefined();
    });

    test('a saved language applied before auto-detect keeps the shared dictionary', () => {
        const savedGlobals = saveRpgMakerGlobals();
        global.resetRpgMakerGlobals();
        PluginManager.parameters = () => ({
            'Default Language': 'zh',
            'Translation Path': 'translations/',
            'Auto Detect Translations': 'true',
            'Translation Mode': 'simple'
        });
        const system = global.$dataSystem;
        global.$dataSystem = null;
        try {
            global.loadPlugin();
            const manager = window.$translationManager;
            const loadLanguage = jest.spyOn(manager, 'loadLanguage');
            ConfigManager.applyData({ language: 'en' });
            const englishLoadsBefore = loadLanguage.mock.calls.filter((call) => call[0] === 'en').length;
            expect(englishLoadsBefore).toBe(1);
            global.$dataSystem = system;
            DataManager.onLoad(system);
            const englishLoadsDuring = loadLanguage.mock.calls.filter((call) => call[0] === 'en').length;
            expect(englishLoadsDuring).toBeGreaterThan(englishLoadsBefore);

            const english = pending.filter((xhr) => xhr.url === 'translations/en.json');
            expect(english).toHaveLength(1);
            complete(pending.indexOf(english[0]), true, { Level: 'English Level' });
            pending.forEach((xhr, index) => {
                if (xhr !== english[0]) complete(index, false);
            });

            expect(ConfigManager.makeData().language).toBe('en');
            expect(manager.getCurrentLanguage()).toBe('en');
            expect(manager._isInitialized).toBe(true);
            expect(manager.getAvailableLanguages()).toContain('en');
            expect(manager.translate('Level')).toBe('English Level');
            const requests = pending.length;
            manager.setLanguage('en');
            expect(pending).toHaveLength(requests);
            expect(manager.translate('Level')).toBe('English Level');
        } finally {
            restoreRpgMakerGlobals(savedGlobals);
        }
    });

    test('repeated initialization keeps the first valid default-language dictionary', () => {
        const savedGlobals = saveRpgMakerGlobals();
        global.resetRpgMakerGlobals();
        const system = global.$dataSystem;
        global.$dataSystem = null;
        try {
            global.loadPlugin();
            const manager = window.$translationManager;
            const loadLanguage = jest.spyOn(manager, 'loadLanguage');
            const chineseLoadsBefore = loadLanguage.mock.calls.filter((call) => call[0] === 'zh').length;
            expect(chineseLoadsBefore).toBe(0);
            global.$dataSystem = system;
            DataManager.onLoad(system);
            const chineseLoadsDuring = loadLanguage.mock.calls.filter((call) => call[0] === 'zh').length;
            expect(chineseLoadsDuring).toBeGreaterThan(1);

            const chinese = pending.filter((xhr) => xhr.url === 'translations/zh.json');
            expect(chinese).toHaveLength(1);
            complete(pending.indexOf(chinese[0]), true, { Level: '等級' });

            expect(manager._isInitialized).toBe(true);
            expect(manager.getCurrentLanguage()).toBe('zh');
            expect(manager.translate('Level')).toBe('等級');
        } finally {
            restoreRpgMakerGlobals(savedGlobals);
        }
    });

    test('a saved English selection translates when the default load fails, in either order', () => {
        const savedGlobals = saveRpgMakerGlobals();
        try {
            ['default load first', 'saved selection first'].forEach((order) => {
                pending.length = 0;
                global.resetRpgMakerGlobals();
                const system = global.$dataSystem;
                global.$dataSystem = null;
                global.loadPlugin();
                const manager = window.$translationManager;
                global.$dataSystem = system;
                ConfigManager.applyData({ language: 'en' });
                DataManager.onLoad(system);

                const zhIndexes = [];
                let enIndex = -1;
                pending.forEach((xhr, index) => {
                    if (xhr.url === 'translations/zh.json') zhIndexes.push(index);
                    if (xhr.url === 'translations/en.json') enIndex = index;
                });
                expect(zhIndexes.length).toBeGreaterThan(0);
                expect(enIndex).toBeGreaterThanOrEqual(0);
                const failDefault = () => zhIndexes.forEach((index) => complete(index, false));
                const succeedSaved = () => complete(enIndex, true, { Level: 'English Level' });
                if (order === 'default load first') {
                    failDefault();
                    succeedSaved();
                } else {
                    succeedSaved();
                    failDefault();
                }

                expect(manager.getCurrentLanguage()).toBe('en');
                expect(manager.translate('Level')).toBe('English Level');
                expect(manager._isInitialized).toBe(false);
            });
        } finally {
            restoreRpgMakerGlobals(savedGlobals);
        }
    });

    test('a saved language that loads before system data still refreshes once', () => {
        const savedGlobals = saveRpgMakerGlobals();
        try {
            global.resetRpgMakerGlobals();
            global.$dataSystem = null;
            Object.defineProperty(TextManager, 'currencyUnit', {
                configurable: true,
                get: function () {
                    return global.$dataSystem.currencyUnit;
                }
            });
            global.loadPlugin();
            const manager = window.$translationManager;
            const refresh = jest.fn();
            manager.onRefresh(refresh);
            ConfigManager.applyData({ language: 'en' });
            const english = pending.filter((xhr) => xhr.url === 'translations/en.json');
            expect(english).toHaveLength(1);
            complete(pending.indexOf(english[0]), true, { Level: 'English Level' });
            expect(refresh).toHaveBeenCalledTimes(1);
            expect(manager.getCurrentLanguage()).toBe('en');
        } finally {
            restoreRpgMakerGlobals(savedGlobals);
        }
    });

    test('reapplying the active language through config invalidates a pending load', () => {
        window.$translationManager = tm;
        ConfigManager.applyData({ language: 'en' });
        ConfigManager.applyData({ language: 'zh' });
        expect(pending).toHaveLength(1);
        complete(0, true, { Level: 'Level' });
        expect(ConfigManager.makeData().language).toBe('zh');
        expect(tm.getCurrentLanguage()).toBe('zh');
        expect(tm.translate('Level')).toBe('等級');
        expect(tm._applyTranslations).not.toHaveBeenCalled();
        expect(tm._refreshAllWindows).not.toHaveBeenCalled();
    });
});
