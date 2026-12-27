import Adw from 'gi://Adw?version=1';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk?version=4.0';

import {languageCode, resolveStrings} from '../src/i18n.js';
import {
    ThemeController,
    buildColorsCss,
    buildStructureCss,
    contrastFg,
    lineHeightPx,
    parseColor,
    recolorSvgTexture,
    resolveFallbackState,
    themeController,
} from '../src/theme.js';
import {BlockArt, blockArtRects} from '../src/components/BlockArt.js';
import {MainWindow} from '../src/components/MainWindow.js';
import {ButtonsPage} from '../src/pages/ButtonsPage.js';
import {ContainersPage} from '../src/pages/ContainersPage.js';
import {DialogsPage} from '../src/pages/DialogsPage.js';
import {InputsPage} from '../src/pages/InputsPage.js';
import {ListsPage} from '../src/pages/ListsPage.js';
import {MiscPage} from '../src/pages/MiscPage.js';
import {WelcomePage} from '../src/pages/WelcomePage.js';

function assert(cond, msg) {
    if (!cond) throw new Error(`Assertion failed: ${msg}`);
}

function assertEq(actual, expected, msg) {
    if (actual !== expected) {
        throw new Error(`${msg}: expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
    }
}

function canonicalJson(val) {
    if (Array.isArray(val)) return JSON.stringify(val.map(v => JSON.parse(canonicalJson(v))));
    if (val && typeof val === 'object') {
        const sorted = {};
        for (const k of Object.keys(val).sort()) {
            sorted[k] = JSON.parse(canonicalJson(val[k]));
        }
        return JSON.stringify(sorted);
    }
    return JSON.stringify(val);
}

function testParseColor() {
    const c1 = parseColor('0x80ff0000');
    assert(c1 !== null, '0x80ff0000 parses');
    assertEq(c1.r, 255, '0x80ff0000.r');
    assertEq(c1.g, 0, '0x80ff0000.g');
    assertEq(c1.b, 0, '0x80ff0000.b');
    assert(Math.abs(c1.a - 0x80 / 255) < 1e-4, '0x80ff0000.a');

    const c2 = parseColor('rgb(10, 20, 30)');
    assertEq(JSON.stringify(c2), JSON.stringify({r: 10, g: 20, b: 30, a: 1}), 'rgb(10,20,30)');

    const c3 = parseColor('rgba(10, 20, 30, 0.5)');
    assertEq(JSON.stringify(c3), JSON.stringify({r: 10, g: 20, b: 30, a: 0.5}), 'rgba(10,20,30,0.5)');

    assertEq(parseColor('rgb(33ccffee)'), null, 'rgb(8 hex) rejected');
    assertEq(parseColor('rgba(10, 20, 30, .)'), null, 'malformed alpha rejected');
    assertEq(parseColor('rgba(10, 20, 30)'), null, 'rgba without alpha rejected');
    assertEq(parseColor('rgb(10, 20, 30, 0.5)'), null, 'rgb with alpha rejected');

    // WCAG contrastFg picks theme bg/fg when >= 4.5:1, falls back to #000/#fff otherwise, and always returns opaque alpha
    const darkBg = {r: 26, g: 27, b: 38, a: 0.5};
    const lightFg = {r: 192, g: 202, b: 245, a: 1};
    const brightAccent = {r: 255, g: 159, b: 10, a: 1};
    const midBlue = {r: 30, g: 102, b: 245, a: 1};
    const deepBlue = {r: 20, g: 60, b: 150, a: 1};
    const lightBg = {r: 239, g: 241, b: 245, a: 1};
    const darkFg = {r: 76, g: 79, b: 105, a: 1};
    const onBright = contrastFg(brightAccent, darkBg, lightFg);
    assertEq(onBright.a, 1, 'contrastFg on bright accent is opaque');
    assertEq(onBright.r, 26, 'contrastFg picks dark bg on bright orange');
    const onMidBlue = contrastFg(midBlue, lightBg, darkFg);
    assertEq(onMidBlue.r, 255, 'contrastFg falls back to pure white when theme bg/fg < 4.5:1');
    const onDeepBlue = contrastFg(deepBlue, lightBg, darkFg);
    assertEq(onDeepBlue.r, 239, 'contrastFg picks theme light bg when contrast >= 4.5:1');
}

function testResolverAndCssParity() {
    const here = GLib.path_get_dirname(import.meta.url.replace('file://', ''));
    const projectRoot = GLib.path_get_dirname(here);
    const fixturesRoot = GLib.build_filenamev([projectRoot, 'tests', 'fixtures', 'themes']);
    const expectedRoot = GLib.build_filenamev([projectRoot, 'tests', 'fixtures', 'expected']);

    const prevDir = GLib.getenv('OMARCHY_GTK_THEME_DIR');
    const prevRound = GLib.getenv('OMARCHY_GTK_ROUNDING');
    const prevReduce = GLib.getenv('OMARCHY_GTK_REDUCE_MOTION');

    try {
        const dir = Gio.File.new_for_path(fixturesRoot);
        const iter = dir.enumerate_children('standard::name,standard::type', Gio.FileQueryInfoFlags.NONE, null);
        let info;
        let checked = 0;
        while ((info = iter.next_file(null)) !== null) {
            if (info.get_file_type() !== Gio.FileType.DIRECTORY) continue;
            const themeName = info.get_name();
            const themeDir = GLib.build_filenamev([fixturesRoot, themeName]);
            const [, rawExpected] = GLib.file_get_contents(
                GLib.build_filenamev([expectedRoot, `${themeName}.json`])
            );
            const expectedByRadius = JSON.parse(new TextDecoder().decode(rawExpected));
            for (const radius of [0, 8]) {
                GLib.setenv('OMARCHY_GTK_THEME_DIR', themeDir, true);
                GLib.setenv('OMARCHY_GTK_ROUNDING', String(radius), true);
                GLib.setenv('OMARCHY_GTK_REDUCE_MOTION', '1', true);
                const st = resolveFallbackState();
                assert(st !== null, `resolveFallbackState returns state for ${themeName}`);
                const colorsCss = buildColorsCss(st);
                const structureCss = buildStructureCss(st);
                assert(colorsCss.includes('--om-accent-fg:'), 'colors CSS has --om-accent-fg');
                assert(colorsCss.includes('--om-chevron:'), 'colors CSS has --om-chevron');
                assert(colorsCss.includes('--disabled-opacity: 100%;'), 'colors CSS disables Adwaita double-dim');
                assert(!colorsCss.includes('--om-fg-darker-14:'), 'dead --om-fg-darker-14 removed');
                assert(!colorsCss.includes('--om-fg-rule:'), 'dead --om-fg-rule removed');
                assert(!colorsCss.includes('--om-fg-38:'), 'dead --om-fg-38 removed');
                assert(structureCss.includes('.sidebar-pane:dir(ltr)'), 'structure CSS has .sidebar-pane divider');

                const expectedEntryH =
                    lineHeightPx(st.tokens.font.body, st.tokens.font.resolvedFamily) +
                    2 * st.tokens.spacing.inputPaddingY;
                assert(
                    structureCss.includes(
                        `entry, spinbutton, passwordentry, searchentry, .entry:not(row) { min-height: ${expectedEntryH}px;`
                    ),
                    `structure CSS uses real Pango lineHeightPx for entry min-height (${expectedEntryH}px)`
                );

                const p1 = new Gtk.CssProvider();
                const p2 = new Gtk.CssProvider();
                const parseErrs = [];
                const onParseErr = (_p, sec, err) =>
                    parseErrs.push(`${sec.to_string()}: ${err.message}`);
                p1.connect('parsing-error', onParseErr);
                p2.connect('parsing-error', onParseErr);
                p1.load_from_string(colorsCss);
                p2.load_from_string(structureCss);
                assertEq(parseErrs.length, 0, `${themeName} r=${radius} CSS parse errors: ${parseErrs.join('; ')}`);

                if (themeName === 'tokyo-night' && radius === 0) {
                    const prevFont = GLib.getenv('OMARCHY_GTK_FONT_FAMILY');
                    GLib.setenv('OMARCHY_GTK_FONT_FAMILY', 'monospace', true);
                    // src/style.css is the standalone baseline, generated with motion enabled.
                    GLib.setenv('OMARCHY_GTK_REDUCE_MOTION', '0', true);
                    try {
                        const baseSt = resolveFallbackState();
                        const [, styleBytes] = GLib.file_get_contents(
                            GLib.build_filenamev([projectRoot, 'src', 'style.css'])
                        );
                        const styleBody = new TextDecoder()
                            .decode(styleBytes)
                            .replace(/^\/\*.*?\*\/\n/, '');
                        assertEq(
                            `${buildColorsCss(baseSt)}\n${buildStructureCss(baseSt)}\n`,
                            styleBody,
                            'tokyo-night r=0 JS CSS matches src/style.css'
                        );
                    } finally {
                        GLib.setenv('OMARCHY_GTK_REDUCE_MOTION', '1', true);
                        if (prevFont === null)
                            GLib.unsetenv('OMARCHY_GTK_FONT_FAMILY');
                        else GLib.setenv('OMARCHY_GTK_FONT_FAMILY', prevFont, true);
                    }
                }

                const ct = expectedByRadius[String(radius)];
                const ft = st.tokens;
                assertEq(canonicalJson(ft.palette), canonicalJson(ct.palette), `${themeName} r=${radius} palette`);
                assertEq(canonicalJson(ft.roles), canonicalJson(ct.roles), `${themeName} r=${radius} roles`);
                for (const k of Object.keys(ft.font)) {
                    if (k === 'resolvedFamily') continue; // depends on the machine's fontconfig
                    assertEq(ft.font[k], ct.font[k], `${themeName} r=${radius} font.${k}`);
                }
                for (const k of Object.keys(ft.spacing)) {
                    assertEq(ft.spacing[k], ct.spacing[k], `${themeName} r=${radius} spacing.${k}`);
                }
                for (const k of Object.keys(ft.controls)) {
                    assertEq(
                        canonicalJson(ft.controls[k]),
                        canonicalJson(ct.controls[k]),
                        `${themeName} r=${radius} controls.${k}`
                    );
                }
                checked += 1;
            }
        }
        iter.close(null);
        assert(checked > 0, 'checked at least one fixture theme');
    } finally {
        if (prevDir === null) GLib.unsetenv('OMARCHY_GTK_THEME_DIR');
        else GLib.setenv('OMARCHY_GTK_THEME_DIR', prevDir, true);
        if (prevRound === null) GLib.unsetenv('OMARCHY_GTK_ROUNDING');
        else GLib.setenv('OMARCHY_GTK_ROUNDING', prevRound, true);
        if (prevReduce === null) GLib.unsetenv('OMARCHY_GTK_REDUCE_MOTION');
        else GLib.setenv('OMARCHY_GTK_REDUCE_MOTION', prevReduce, true);
    }
}

function testPagesReactiveSpacing() {
    if (!Gtk.init_check()) return;
    Adw.init();
    const prevCurrent = themeController._current;
    try {
        const base = JSON.parse(JSON.stringify(themeController.state));
        base.spacing.rowPaddingX = 12;
        base.spacing.panelPadding = 18;
        base.spacing.md = 6;
        themeController._current = base;

        const pages = [
            new WelcomePage(),
            new ButtonsPage(),
            new InputsPage(),
            new ListsPage(),
            new ContainersPage(),
            new DialogsPage(),
            new MiscPage(),
        ];

        const welcome = pages[0];
        assertEq(welcome._titleLabel.margin_top, 12, 'WelcomePage initial margin_top');

        const updated = JSON.parse(JSON.stringify(base));
        updated.spacing.rowPaddingX = 25;
        updated.spacing.panelPadding = 31;
        updated.spacing.md = 11;
        themeController._current = updated;
        themeController._emit();

        assertEq(welcome._titleLabel.margin_top, 25, 'WelcomePage margin_top reacts to spacing change');
        assertEq(welcome._descLabel.margin_top, 11, 'WelcomePage desc margin_top reacts to spacing change');
        assertEq(welcome._featuresGroup.margin_top, 31, 'WelcomePage featuresGroup margin_top reacts to spacing change');

        // Run dispose/unref cleanly (destroy signal is emitted on widget dispose/unparent).
        for (const p of pages) {
            p.run_dispose();
        }

        const win = new MainWindow(null);
        const firstWelcome = win._currentPageWidget;
        win._showPage('buttons', 'Buttons');
        const buttonsPage = win._currentPageWidget;
        assert(buttonsPage instanceof ButtonsPage, 'MainWindow switches to ButtonsPage');
        win._showPage('welcome', 'Welcome');
        assertEq(win._currentPageWidget, firstWelcome, 'MainWindow caches WelcomePage instance');
        win._showPage('buttons', 'Buttons');
        assertEq(win._currentPageWidget, buttonsPage, 'MainWindow caches ButtonsPage instance');
        win.destroy();
    } finally {
        themeController._current = prevCurrent;
    }
}

function testI18nLanguageResolution() {
    assertEq(languageCode('pt-BR\n'), 'pt-BR', 'pt-BR languageCode');
    assertEq(languageCode('de'), 'de', 'de languageCode');
    assertEq(languageCode('fil'), 'fil', 'fil languageCode');
    assertEq(languageCode(''), 'en', 'empty languageCode -> en');
    assertEq(languageCode('Portuguese'), 'en', 'invalid languageCode -> en');
    assertEq(
        resolveStrings('pt-BR')['common.search'],
        'Buscar...',
        'pt-BR common.search'
    );
    assertEq(
        resolveStrings('pt-PT')['common.search'],
        'Procurar...',
        'pt-PT falls back to pt'
    );
    assertEq(
        resolveStrings('de-AT')['common.cancel'],
        'Abbrechen',
        'de-AT falls back to de'
    );
    assertEq(
        resolveStrings('xx')['common.confirm'],
        'Confirm',
        'unknown language falls back to en'
    );
}

function copyDirRecursive(srcPath, dstPath) {
    GLib.mkdir_with_parents(dstPath, 0o755);
    const src = Gio.File.new_for_path(srcPath);
    const iter = src.enumerate_children(
        'standard::name,standard::type',
        Gio.FileQueryInfoFlags.NONE,
        null
    );
    let info;
    while ((info = iter.next_file(null)) !== null) {
        const name = info.get_name();
        const s = GLib.build_filenamev([srcPath, name]);
        const d = GLib.build_filenamev([dstPath, name]);
        if (info.get_file_type() === Gio.FileType.DIRECTORY) {
            copyDirRecursive(s, d);
        } else {
            Gio.File.new_for_path(s).copy(
                Gio.File.new_for_path(d),
                Gio.FileCopyFlags.OVERWRITE,
                null,
                null
            );
        }
    }
    iter.close(null);
}

function removeDirRecursive(dirPath) {
    if (!GLib.file_test(dirPath, GLib.FileTest.EXISTS)) return;
    const f = Gio.File.new_for_path(dirPath);
    if (GLib.file_test(dirPath, GLib.FileTest.IS_DIR)) {
        const iter = f.enumerate_children(
            'standard::name',
            Gio.FileQueryInfoFlags.NONE,
            null
        );
        let info;
        while ((info = iter.next_file(null)) !== null) {
            removeDirRecursive(GLib.build_filenamev([dirPath, info.get_name()]));
        }
        iter.close(null);
    }
    f.delete(null);
}

function pumpContextUntil(pred, timeoutMs) {
    const ctx = GLib.MainContext.default();
    const deadline = GLib.get_monotonic_time() + timeoutMs * 1000;
    while (GLib.get_monotonic_time() < deadline) {
        if (pred()) return true;
        while (ctx.iteration(false)) {
            if (pred()) return true;
        }
        GLib.usleep(10_000);
    }
    return pred();
}

function testLiveThemeSwitch() {
    const here = GLib.path_get_dirname(import.meta.url.replace('file://', ''));
    const projectRoot = GLib.path_get_dirname(here);
    const fixturesRoot = GLib.build_filenamev([
        projectRoot,
        'tests',
        'fixtures',
        'themes',
    ]);
    const tmpRoot = GLib.dir_make_tmp('omarchy-gtk-live-XXXXXX');
    const stateHome = GLib.build_filenamev([tmpRoot, 'state']);
    const configHome = GLib.build_filenamev([tmpRoot, 'config']);
    const runtimeDir = GLib.build_filenamev([tmpRoot, 'runtime']);
    const currentDir = GLib.build_filenamev([stateHome, 'omarchy', 'current']);
    const omarchyConfig = GLib.build_filenamev([configHome, 'omarchy']);
    GLib.mkdir_with_parents(currentDir, 0o755);
    GLib.mkdir_with_parents(omarchyConfig, 0o755);
    GLib.mkdir_with_parents(runtimeDir, 0o755);

    const saved = {};
    const keys = [
        'XDG_STATE_HOME',
        'XDG_CONFIG_HOME',
        'XDG_RUNTIME_DIR',
        'HYPRLAND_INSTANCE_SIGNATURE',
        'OMARCHY_GTK_THEME_DIR',
        'OMARCHY_UI_THEME_DIR',
        'OMARCHY_GTK_ROUNDING',
        'OMARCHY_GTK_REDUCE_MOTION',
    ];
    for (const k of keys) saved[k] = GLib.getenv(k);

    const controller = new ThemeController();
    try {
        copyDirRecursive(
            GLib.build_filenamev([fixturesRoot, 'tokyo-night']),
            GLib.build_filenamev([currentDir, 'theme'])
        );
        GLib.file_set_contents(
            GLib.build_filenamev([currentDir, 'theme.name']),
            'tokyo-night\n'
        );

        GLib.setenv('XDG_STATE_HOME', stateHome, true);
        GLib.setenv('XDG_CONFIG_HOME', configHome, true);
        GLib.setenv('XDG_RUNTIME_DIR', runtimeDir, true);
        GLib.unsetenv('HYPRLAND_INSTANCE_SIGNATURE');
        GLib.unsetenv('OMARCHY_GTK_THEME_DIR');
        GLib.unsetenv('OMARCHY_UI_THEME_DIR');
        GLib.setenv('OMARCHY_GTK_ROUNDING', '0', true);
        GLib.setenv('OMARCHY_GTK_REDUCE_MOTION', '0', true);

        const events = [];
        let fadingDuringHook = null;
        controller.subscribe(st => {
            fadingDuringHook = controller.fading;
            events.push(st);
        });
        controller.init(GLib.build_filenamev([projectRoot, 'src', 'style.css']));

        assertEq(controller.state.themeName, 'tokyo-night', 'starts on tokyo-night');
        assertEq(controller.state.revision, 0, 'initial revision is 0');
        assertEq(events.length, 0, 'initial load does not emit changed');

        // Simulate `omarchy theme set`: copy to next-theme, replace theme dir, write theme.name.
        const nextTheme = GLib.build_filenamev([currentDir, 'next-theme']);
        const liveTheme = GLib.build_filenamev([currentDir, 'theme']);
        copyDirRecursive(
            GLib.build_filenamev([fixturesRoot, 'catppuccin-latte']),
            nextTheme
        );
        removeDirRecursive(liveTheme);
        Gio.File.new_for_path(nextTheme).move(
            Gio.File.new_for_path(liveTheme),
            Gio.FileCopyFlags.NONE,
            null,
            null
        );
        GLib.file_set_contents(
            GLib.build_filenamev([currentDir, 'theme.name']),
            'catppuccin-latte\n'
        );

        assert(
            pumpContextUntil(() => events.length >= 1, 3000),
            'live switch delivered within 3s'
        );
        assertEq(events.length, 1, 'one theme switch delivers one event');
        assertEq(events[0].themeName, 'catppuccin-latte', 'switched to catppuccin-latte');
        assertEq(events[0].mode, 'light', 'switched to light mode');
        assertEq(events[0].revision, 1, 'revision bumped to 1');
        assertEq(fadingDuringHook, false, 'not fading during changed hook');
        assertEq(controller.fading, true, 'fade started after color change');

        assert(
            pumpContextUntil(() => !controller.fading, 2000),
            'fade settled within 2s'
        );
        assertEq(
            controller._paintState.tokens.palette.background,
            '#eff1f5ff',
            'paint state landed exactly on catppuccin-latte background'
        );

        // Language-only change must bump revision without triggering a color fade.
        GLib.file_set_contents(
            GLib.build_filenamev([omarchyConfig, 'language']),
            'pt-BR\n'
        );
        assert(
            pumpContextUntil(() => events.length >= 2, 3000),
            'language change delivered within 3s'
        );
        assertEq(events[1].revision, 2, 'revision bumped to 2 on language change');
        assertEq(events[1].language, 'pt-BR', 'language updated to pt-BR');
        assertEq(
            events[1].strings['common.search'],
            'Buscar...',
            'strings updated for pt-BR'
        );
        assertEq(controller.fading, false, 'language-only change does not trigger fade');
    } finally {
        controller.dispose();
        for (const k of keys) {
            if (saved[k] === null) GLib.unsetenv(k);
            else GLib.setenv(k, saved[k], true);
        }
        removeDirRecursive(tmpRoot);
    }
}

testParseColor();
testI18nLanguageResolution();
testResolverAndCssParity();

function testPythonJsSyntheticParity() {
    const here = GLib.path_get_dirname(import.meta.url.replace('file://', ''));
    const projectRoot = GLib.path_get_dirname(here);
    const tmp = GLib.dir_make_tmp('omarchy-gtk-pyjs-XXXXXX');
    const saved = {
        dir: GLib.getenv('OMARCHY_GTK_THEME_DIR'),
        round: GLib.getenv('OMARCHY_GTK_ROUNDING'),
        reduce: GLib.getenv('OMARCHY_GTK_REDUCE_MOTION'),
        font: GLib.getenv('OMARCHY_GTK_FONT_FAMILY'),
    };
    try {
        GLib.file_set_contents(
            `${tmp}/colors.toml`,
            'mode = "dark"\nforeground = "#c0caf5"\nbackground = "#1a1b26cc"\naccent = "#7aa2f7"\n'
        );
        GLib.file_set_contents(
            `${tmp}/shell.toml`,
            '[font]\nbase-size = 15\n[spacing]\nscale = 0.5\n[controls]\nnormal-border-width = 2\nnormal-fill-alpha = 0.3\nhover-cursor-border = "accent foreground 45deg"\nselected-border-width = 1\n'
        );
        GLib.setenv('OMARCHY_GTK_THEME_DIR', tmp, true);
        GLib.setenv('OMARCHY_GTK_REDUCE_MOTION', '1', true);
        GLib.setenv('OMARCHY_GTK_FONT_FAMILY', 'monospace', true);
        for (const r of [0, 6]) {
            GLib.setenv('OMARCHY_GTK_ROUNDING', String(r), true);
            const st = resolveFallbackState();
            const jsCss = `${buildColorsCss(st)}\n${buildStructureCss(st)}\n`;
            const proc = Gio.Subprocess.new(
                ['python3', `${projectRoot}/bin/omarchy-gtk-apply`, '--print-gtk4'],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
            );
            const [, pyCss] = proc.communicate_utf8(null, null);
            const pyBody = pyCss.replace(/^\/\*.*?\*\/\n/, '');
            assertEq(jsCss, pyBody, `synthetic edge-case JS vs Python GTK4 CSS parity r=${r}`);
        }
    } finally {
        for (const [key, val] of [
            ['OMARCHY_GTK_THEME_DIR', saved.dir],
            ['OMARCHY_GTK_ROUNDING', saved.round],
            ['OMARCHY_GTK_REDUCE_MOTION', saved.reduce],
            ['OMARCHY_GTK_FONT_FAMILY', saved.font],
        ]) {
            if (val === null) GLib.unsetenv(key);
            else GLib.setenv(key, val, true);
        }
        removeDirRecursive(tmp);
    }
}

function testInvalidInputParity() {
    const here = GLib.path_get_dirname(import.meta.url.replace('file://', ''));
    const projectRoot = GLib.path_get_dirname(here);
    const tmp = GLib.dir_make_tmp('omarchy-gtk-invalid-XXXXXX');
    const keys = ['OMARCHY_GTK_THEME_DIR', 'OMARCHY_GTK_ROUNDING', 'OMARCHY_GTK_FONT_FAMILY'];
    const saved = keys.map(k => GLib.getenv(k));
    try {
        GLib.file_set_contents(
            `${tmp}/colors.toml`,
            'foreground = "oops"\ncolor7 = "#112233"\ndark_foreground = "nope"\nmuted = "bad"\n'
        );
        GLib.setenv('OMARCHY_GTK_THEME_DIR', tmp, true);
        GLib.setenv('OMARCHY_GTK_FONT_FAMILY', 'monospace', true);
        // Odd control heights also exercise the knob/track parity rules.
        for (const [rounding, height, base] of [['Infinity', 31, 'Infinity'], ['nan', 41, '0'], ['7', 53, '13']]) {
            GLib.file_set_contents(
                `${tmp}/shell.toml`,
                `[font]\nbase-size = ${base}\n[spacing]\ncontrol-height = ${height}\nmeter-thickness = 5\n[controls]\nnormal-border-width = 3\n`
            );
            GLib.setenv('OMARCHY_GTK_ROUNDING', rounding, true);
            const st = resolveFallbackState();
            const jsCss = `${buildColorsCss(st)}\n${buildStructureCss(st)}\n`;
            const proc = Gio.Subprocess.new(
                ['python3', `${projectRoot}/bin/omarchy-gtk-apply`, '--print-gtk4'],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE
            );
            const [, pyCss] = proc.communicate_utf8(null, null);
            assertEq(jsCss, pyCss.replace(/^\/\*.*?\*\/\n/, ''), `invalid input parity rounding=${rounding} height=${height}`);
        }
    } finally {
        keys.forEach((k, i) => (saved[i] === null ? GLib.unsetenv(k) : GLib.setenv(k, saved[i], true)));
        removeDirRecursive(tmp);
    }
}

function testCrispDrawing() {
    const here = GLib.path_get_dirname(import.meta.url.replace('file://', ''));
    const projectRoot = GLib.path_get_dirname(here);
    // Every inked half cell is covered exactly once, by merged rectangles.
    const art = blockArtRects('\n ▄█▀\n██ ');
    assertEq(art.columns, 4, 'block art columns');
    assertEq(art.rows, 4, 'block art rows');
    const cells = art.rects.flatMap(({x, y, w, h}) =>
        Array.from({length: w * h}, (_, i) => `${x + (i % w)},${y + Math.floor(i / w)}`)
    );
    assertEq(new Set(cells).size, cells.length, 'block art rectangles overlap');
    assertEq(cells.sort().join(' '), '0,2 0,3 1,1 1,2 1,3 2,0 2,1 3,0', 'block art cells');

    // The art shrinks in whole pixels when the width is short, and keeps its proportions.
    if (Gtk.init_check()) {
        const logo = new BlockArt('█'.repeat(10));
        const [minWidth, width] = logo.measure(Gtk.Orientation.HORIZONTAL, -1);
        assertEq(`${minWidth} ${width}`, '10 70', 'block art width');
        const height = w => logo.measure(Gtk.Orientation.VERTICAL, w)[1];
        assertEq([-1, 500, 70, 69, 35, 10].map(height).join(' '), '16 16 16 14 6 2', 'block art height for width');
    }

    // SVG icons rasterize at the exact device size (24 px at scale 1.25).
    for (const name of ['discord', 'github', 'manual', 'youtube']) {
        const tex = recolorSvgTexture(`${projectRoot}/resources/${name}.svg`, '#ffffff', 30);
        assertEq(`${tex.get_width()}x${tex.get_height()}`, '30x30', `${name}.svg texture size`);
    }
}

testCrispDrawing();
testInvalidInputParity();
testPythonJsSyntheticParity();
testPagesReactiveSpacing();
testLiveThemeSwitch();
print('test_theme.mjs: all checks passed');
