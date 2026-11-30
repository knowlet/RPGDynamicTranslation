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

    test('reapplying the active language through config invalidates a pending load', () => {
        window.$translationManager = tm;
        ConfigManager.applyData({ language: 'en' });
        ConfigManager.applyData({ language: 'zh' });
        complete(0, true, { Level: 'Level' });
        expect(ConfigManager.makeData().language).toBe('zh');
        expect(tm.getCurrentLanguage()).toBe('zh');
        expect(tm.translate('Level')).toBe('等級');
        expect(tm._applyTranslations).not.toHaveBeenCalled();
        expect(tm._refreshAllWindows).not.toHaveBeenCalled();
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

    test('a saved language applied before auto-detect keeps the shared dictionary', () => {
        const parameters = PluginManager.parameters;
        const savedSystem = global.$dataSystem;
        PluginManager.parameters = () => ({
            'Default Language': 'zh',
            'Translation Path': 'translations/',
            'Auto Detect Translations': 'true',
            'Translation Mode': 'simple'
        });
        global.$dataSystem = null;
        try {
            global.loadPlugin();
            const manager = window.$translationManager;
            const loadLanguage = jest.spyOn(manager, 'loadLanguage');
            ConfigManager.applyData({ language: 'en' });
            global.$dataSystem = savedSystem;
            DataManager.onLoad(savedSystem);

            const englishLoads = loadLanguage.mock.calls.filter((call) => call[0] === 'en');
            expect(englishLoads.length).toBeGreaterThan(1);
            const english = pending.filter((xhr) => xhr.url === 'translations/en.json');
            expect(english).toHaveLength(1);
            complete(pending.indexOf(english[0]), true, { Level: 'English Level' });
            pending.forEach((xhr, index) => {
                if (xhr !== english[0]) complete(index, false);
            });

            expect(ConfigManager.makeData().language).toBe('en');
            expect(manager.getCurrentLanguage()).toBe('en');
            expect(manager._isInitialized).toBe(true);
            expect(manager.translate('Level')).toBe('English Level');
            const requests = pending.length;
            manager.setLanguage('en');
            expect(pending).toHaveLength(requests);
            expect(manager.translate('Level')).toBe('English Level');
        } finally {
            PluginManager.parameters = parameters;
            global.$dataSystem = savedSystem;
        }
    });

    test('repeated initialization keeps the first valid default-language dictionary', () => {
        const savedSystem = global.$dataSystem;
        global.$dataSystem = null;
        try {
            global.loadPlugin();
            const manager = window.$translationManager;
            const loadLanguage = jest.spyOn(manager, 'loadLanguage');
            global.$dataSystem = savedSystem;
            DataManager.onLoad(savedSystem);

            const chineseLoads = loadLanguage.mock.calls.filter((call) => call[0] === 'zh');
            expect(chineseLoads.length).toBeGreaterThan(1);
            const chinese = pending.filter((xhr) => xhr.url === 'translations/zh.json');
            expect(chinese.length).toBeGreaterThan(0);
            complete(pending.indexOf(chinese[0]), true, { Level: '等級' });
            for (let i = 1; i < chinese.length; i++) {
                complete(pending.indexOf(chinese[i]), false);
            }

            expect(chinese).toHaveLength(1);
            expect(manager._isInitialized).toBe(true);
            expect(manager.getCurrentLanguage()).toBe('zh');
            expect(manager.translate('Level')).toBe('等級');
        } finally {
            global.$dataSystem = savedSystem;
        }
    });
});
