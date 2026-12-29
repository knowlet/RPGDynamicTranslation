require('./setup');

describe('Translation dictionary property names', () => {
    let tm;
    let originalSend;

    beforeEach(() => {
        jest.spyOn(console, 'log').mockImplementation(() => {});
        jest.spyOn(console, 'warn').mockImplementation(() => {});
        jest.spyOn(Math, 'random').mockReturnValue(0);
        originalSend = XMLHttpRequest.prototype.send;
        global.resetRpgMakerGlobals();
        global.loadPlugin();
        tm = new window.TranslationManager();
        tm._isInitialized = true;
    });

    afterEach(() => {
        XMLHttpRequest.prototype.send = originalSend;
        jest.restoreAllMocks();
    });

    function loadDictionary(json) {
        XMLHttpRequest.prototype.send = function () {
            this.status = 200;
            this.responseText = json;
            this.onload();
        };
        const loaded = jest.fn();
        tm.loadLanguage('zh', loaded);
        expect(loaded).toHaveBeenCalledTimes(1);
        expect(loaded).toHaveBeenCalledWith(true);
    }

    const inheritedNames = ['constructor', 'toString', 'valueOf', '__proto__', 'hasOwnProperty'];

    test.each(inheritedNames)('missing %s stays untranslated', (name) => {
        loadDictionary('{"Hello":"你好"}');
        expect(tm.translate(name)).toBe(name);
    });

    test.each(inheritedNames)('missing trimmed %s preserves the original whitespace', (name) => {
        loadDictionary('{"Hello":"你好"}');
        const original = '  ' + name + '  ';
        expect(tm.translate(original)).toBe(original);
    });

    test.each(inheritedNames)('an explicitly translated %s remains usable', (name) => {
        loadDictionary('{"' + name + '":"明確翻譯"}');
        expect(tm.translate(name)).toBe('明確翻譯');
        expect(tm.translate('  ' + name + '  ')).toBe('明確翻譯');
    });

    test('full mode accepts a hasOwnProperty translation while matching substrings', () => {
        loadDictionary('{"hasOwnProperty":"擁有屬性","Hello\\nWorld":"你好\\n世界"}');
        tm._enableSubstringExtraction = true;
        expect(tm.translate('World')).toBe('世界');
        expect(tm.translate('Unknown')).toBe('Unknown');
    });

    test.each(inheritedNames)('full mode does not return the inherited %s value', (name) => {
        loadDictionary('{"Hello\\nWorld":"你好\\n世界"}');
        tm._enableSubstringExtraction = true;
        expect(tm.translate(name)).toBe(name);
    });

    test('full mode can find a substring in an explicit prototype-named key', () => {
        loadDictionary('{"hasOwnProperty":"擁有屬性","constructor":"建構函式"}');
        tm._enableSubstringExtraction = true;
        const extract = jest.spyOn(tm, '_extractCorrespondingTranslation').mockReturnValue('部分翻譯');
        expect(tm.translate('struct')).toBe('部分翻譯');
        expect(extract).toHaveBeenCalledWith('struct', 'constructor', '建構函式', 3);
    });

    test('own empty strings and ordinary exact or trimmed translations are preserved', () => {
        loadDictionary('{"Silent":"","Hello":"你好"}');
        expect(tm.translate('Silent')).toBe('');
        expect(tm.translate('Hello')).toBe('你好');
        expect(tm.translate('  Hello  ')).toBe('你好');
    });

    test('non-enumerable inherited entries are not treated as translations', () => {
        loadDictionary('{"Hello":"你好"}');
        const prototype = Object.create(null);
        Object.defineProperty(prototype, 'Inherited', { value: '不應使用' });
        Object.setPrototypeOf(tm._translations.zh, prototype);
        expect(tm.translate('Inherited')).toBe('Inherited');
        expect(tm.translate('  Inherited  ')).toBe('  Inherited  ');
        expect(tm.translate('Hello')).toBe('你好');
    });

    test('enumerable inherited entries are ignored by full mode', () => {
        loadDictionary('{"Hello":"你好"}');
        Object.setPrototypeOf(tm._translations.zh, { 'Inherited text': '不應使用' });
        tm._enableSubstringExtraction = true;
        expect(tm.translate('Inherited')).toBe('Inherited');
    });

    test('SetLanguage __proto__ loads a dictionary instead of Object.prototype', () => {
        XMLHttpRequest.prototype.send = function () {
            this.status = 200;
            this.responseText = '{"Hello":"你好"}';
            this.onload();
        };
        window.$translationManager = tm;
        new Game_Interpreter().pluginCommand('SetLanguage', ['__proto__']);
        expect(Object.getPrototypeOf(tm._translations)).toBe(null);
        expect(Object.prototype.hasOwnProperty.call(tm._translations, '__proto__')).toBe(true);
        expect(tm.getCurrentLanguage()).toBe('__proto__');
        expect(tm.translate('Hello')).toBe('你好');
        expect(tm.translate('toString')).toBe('toString');
    });

    test.each(inheritedNames)('SetLanguage %s loads and displays the actual selected language', (name) => {
        const request = jest.fn(function () {
            this.status = 200;
            this.responseText = '{"Hello":"已載入"}';
            this.onload();
        });
        XMLHttpRequest.prototype.send = request;
        window.$translationManager = tm;
        new Game_Interpreter().pluginCommand('SetLanguage', [name]);
        expect(request).toHaveBeenCalledTimes(1);
        expect(tm.getCurrentLanguage()).toBe(name);
        expect(tm.translate('Hello')).toBe('已載入');
        expect(tm.translate('toString')).toBe('toString');
        expect(new Window_Options().statusText(0)).toBe(name.toUpperCase());
    });

    test.each(inheritedNames)('an inherited cached language %s cannot skip the actual load', (name) => {
        const inherited = Object.create(null);
        inherited[name] = { Hello: '錯誤的繼承翻譯' };
        Object.setPrototypeOf(tm._translations, inherited);
        const request = jest.fn(function () {
            this.status = 200;
            this.responseText = '{"Hello":"真正的翻譯"}';
            this.onload();
        });
        XMLHttpRequest.prototype.send = request;
        window.$translationManager = tm;
        new Game_Interpreter().pluginCommand('SetLanguage', [name]);
        expect(request).toHaveBeenCalledTimes(1);
        expect(Object.prototype.hasOwnProperty.call(tm._translations, name)).toBe(true);
        expect(tm.getCurrentLanguage()).toBe(name);
        expect(tm.translate('Hello')).toBe('真正的翻譯');
    });

    test('translate ignores inherited current-language dictionary when no own dictionary exists', () => {
        Object.setPrototypeOf(tm._translations, { zh: { Hello: '錯誤的繼承翻譯' } });
        expect(tm.translate('Hello')).toBe('Hello');
        expect(tm.translate('  Hello  ')).toBe('  Hello  ');
    });

    test('late inherited-name response cannot replace the newest selection', () => {
        const requests = [];
        XMLHttpRequest.prototype.send = function () { requests.push(this); };
        window.$translationManager = tm;
        const interpreter = new Game_Interpreter();
        interpreter.pluginCommand('SetLanguage', ['constructor']);
        interpreter.pluginCommand('SetLanguage', ['en']);
        expect(requests).toHaveLength(2);
        requests[1].status = 200;
        requests[1].responseText = '{"Hello":"English"}';
        requests[1].onload();
        requests[0].status = 200;
        requests[0].responseText = '{"Hello":"晚到的譯文"}';
        requests[0].onload();
        expect(tm.getCurrentLanguage()).toBe('en');
        expect(tm.translate('Hello')).toBe('English');
        expect(new Window_Options().statusText(0)).toBe('English');
    });
});
