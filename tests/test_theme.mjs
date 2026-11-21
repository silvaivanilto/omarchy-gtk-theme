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

testParseColor();
testResolverAndCssParity();
testPagesReactiveSpacing();
print('test_theme.mjs: all checks passed');
