import Adw from 'gi://Adw?version=1';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk?version=4.0';

import {
    buildColorsCss,
    buildStructureCss,
    lineHeightPx,
    parseColor,
    resolveFallbackState,
    themeController,
} from '../src/theme.js';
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
}

function testSyncFromNativeUsesCamelCaseSpacing() {
    const requested = [];
    const mockRgba = (r, g, b, a = 1) => ({red: r / 255, green: g / 255, blue: b / 255, alpha: a});
    const spacingValues = {
        xxs: 3,
        xs: 4,
        sm: 6,
        md: 9,
        lg: 12,
        labelGap: 7,
        controlGap: 11,
        rowGap: 13,
        rowPaddingX: 19,
        panelGap: 21,
        panelPadding: 27,
        popupPadding: 23,
    };
    const mockNative = {
        revision: 2,
        theme_name: 'mock-theme',
        dark: false,
        radius: 8,
        reduce_motion: true,
        get_color: path => {
            if (path === 'palette.foreground') return mockRgba(17, 34, 51);
            if (path === 'palette.accent') return mockRgba(68, 85, 102);
            if (path === 'palette.urgent') return mockRgba(200, 10, 20);
            if (path === 'palette.success') return mockRgba(20, 200, 30);
            return null;
        },
        get_font_family: () => 'JetBrainsMono Nerd Font',
        get_spacing: key => {
            requested.push(key);
            return spacingValues[key] ?? 0;
        },
        translate: (k, fb) => fb,
    };

    const prevNative = themeController._nativeTheme;
    const prevCurrent = themeController._current;
    try {
        themeController._nativeTheme = mockNative;
        themeController._syncFromNative();
        const st = themeController.state;
        assertEq(st.source, 'libomarchy-gtk-1', 'native source');
        assertEq(st.spacing.labelGap, 7, 'labelGap read from native');
        assertEq(st.spacing.controlGap, 11, 'controlGap read from native');
        assertEq(st.spacing.rowGap, 13, 'rowGap read from native');
        assertEq(st.spacing.rowPaddingX, 19, 'rowPaddingX read from native');
        assertEq(st.spacing.panelGap, 21, 'panelGap read from native');
        assertEq(st.spacing.panelPadding, 27, 'panelPadding read from native');
        assertEq(st.spacing.popupPadding, 23, 'popupPadding read from native');
        assert(!requested.some(k => k.includes('-')), 'never asks native get_spacing with kebab-case');
    } finally {
        themeController._nativeTheme = prevNative;
        themeController._current = prevCurrent;
    }
}

function testFallbackAndCssParityWithCore() {
    const here = GLib.path_get_dirname(import.meta.url.replace('file://', ''));
    const projectRoot = GLib.path_get_dirname(here);
    const omarchyUiRoot = GLib.build_filenamev([GLib.path_get_dirname(projectRoot), 'omarchy-ui']);
    const fixturesRoot = GLib.build_filenamev([omarchyUiRoot, 'fixtures', 'themes']);
    const coreBin = GLib.build_filenamev([omarchyUiRoot, 'target', 'release', 'omarchy-theme']);
    if (!GLib.file_test(fixturesRoot, GLib.FileTest.IS_DIR)) {
        return;
    }

    const prevDir = GLib.getenv('OMARCHY_UI_THEME_DIR');
    const prevRound = GLib.getenv('OMARCHY_UI_ROUNDING');
    const prevReduce = GLib.getenv('OMARCHY_UI_REDUCE_MOTION');
    const hasCore = GLib.file_test(coreBin, GLib.FileTest.IS_EXECUTABLE);

    try {
        const dir = Gio.File.new_for_path(fixturesRoot);
        const iter = dir.enumerate_children('standard::name,standard::type', Gio.FileQueryInfoFlags.NONE, null);
        let info;
        let checked = 0;
        while ((info = iter.next_file(null)) !== null) {
            if (info.get_file_type() !== Gio.FileType.DIRECTORY) continue;
            const themeName = info.get_name();
            const themeDir = GLib.build_filenamev([fixturesRoot, themeName]);
            for (const radius of [0, 8]) {
                GLib.setenv('OMARCHY_UI_THEME_DIR', themeDir, true);
                GLib.setenv('OMARCHY_UI_ROUNDING', String(radius), true);
                GLib.setenv('OMARCHY_UI_REDUCE_MOTION', '1', true);
                const st = resolveFallbackState();
                assert(st !== null, `resolveFallbackState returns state for ${themeName}`);
                const colorsCss = buildColorsCss(st);
                const structureCss = buildStructureCss(st);
                assert(colorsCss.includes('--om-fg-darker-14:'), 'colors CSS has --om-fg-darker-14');
                assert(colorsCss.includes('--om-fg-rule:'), 'colors CSS has --om-fg-rule');
                assert(colorsCss.includes('--om-fg-38:'), 'colors CSS has --om-fg-38');

                const expectedEntryH =
                    lineHeightPx(st.tokens.font.body, st.tokens.font.resolvedFamily) +
                    2 * st.tokens.spacing.inputPaddingY;
                assert(
                    structureCss.includes(
                        `entry, spinbutton, passwordentry, searchentry, .entry { min-height: ${expectedEntryH}px;`
                    ),
                    `structure CSS uses real Pango lineHeightPx for entry min-height (${expectedEntryH}px)`
                );

                const p1 = new Gtk.CssProvider();
                const p2 = new Gtk.CssProvider();
                p1.load_from_string(colorsCss);
                p2.load_from_string(structureCss);

                if (hasCore) {
                    const proc = Gio.Subprocess.new([coreBin, '--state'], Gio.SubprocessFlags.STDOUT_PIPE);
                    const [ok, stdout] = proc.communicate_utf8(null, null);
                    assert(ok && proc.get_successful(), `omarchy-theme --state succeeded for ${themeName}`);
                    const core = JSON.parse(stdout);
                    const ct = core.tokens;
                    const ft = st.tokens;
                    assertEq(canonicalJson(ft.palette), canonicalJson(ct.palette), `${themeName} r=${radius} palette`);
                    assertEq(canonicalJson(ft.roles), canonicalJson(ct.roles), `${themeName} r=${radius} roles`);
                    for (const k of Object.keys(ft.font)) {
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
                }
                checked += 1;
            }
        }
        iter.close(null);
        assert(checked > 0, 'checked at least one fixture theme');
    } finally {
        if (prevDir === null) GLib.unsetenv('OMARCHY_UI_THEME_DIR');
        else GLib.setenv('OMARCHY_UI_THEME_DIR', prevDir, true);
        if (prevRound === null) GLib.unsetenv('OMARCHY_UI_ROUNDING');
        else GLib.setenv('OMARCHY_UI_ROUNDING', prevRound, true);
        if (prevReduce === null) GLib.unsetenv('OMARCHY_UI_REDUCE_MOTION');
        else GLib.setenv('OMARCHY_UI_REDUCE_MOTION', prevReduce, true);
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

testParseColor();
testSyncFromNativeUsesCamelCaseSpacing();
testFallbackAndCssParityWithCore();
testPagesReactiveSpacing();
print('test_theme.mjs: all checks passed');
