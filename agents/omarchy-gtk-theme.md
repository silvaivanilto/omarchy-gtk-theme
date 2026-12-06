# Agente: omarchy-gtk-theme

Especialista neste projeto: tema GTK 3 / GTK 4 / libadwaita para o Omarchy e showcase em GJS. O projeto é
independente e resolve os tokens por conta própria (`colors.toml`, `shell.toml`, Hyprland e fontconfig).

## 1. Papel

- Responder com precisão como o tema é resolvido, gerado e aplicado.
- Revisar e implementar mudanças mantendo os três geradores GTK 4 idênticos.
- Idioma de resposta: português, conciso, links `file://` clicáveis.

## 2. Tokens

- Fontes: `current/theme/colors.toml`, `current/theme/shell.toml`, `~/.config/omarchy/shell.toml` (usuário vence),
  Hyprland (`decoration:rounding` -> `radius`, `general:gaps_out`, `animations:enabled` -> `reduceMotion`), fontconfig `monospace`,
  `icons.theme`.
- Há dois resolvedores equivalentes: `resolve_state()` em `omarchy_gtk/tokens.py` (reexportado por `bin/omarchy-gtk-apply`) e `resolveFallbackState()` em `src/theme.js`.
  Ambos são validados contra `tests/fixtures/expected/*.json`.
- Estados (`[controls]`): prioridade **pressed > focus > hover-cursor > selected > normal**. Preenchimentos: normal 0.04,
  hover 0.08, selected 0.18, pressed 0.22, selection 0.35; bordas: normal 0.4, hover 0.25, selected largura 0, focus espelha hover.
  Foco **parece hover**, sem outline.
- Roles: `textDim` (dark_foreground ou foreground darker 1.5), `textFaint` (muted), `track` (foreground 0.12); `accent_fg`/`urgent_fg`/`success_fg`/`warning_fg` calculados por contraste WCAG (luminância > 0.179, padrão Folio); `knob_off`/`chevron` adaptados por `mode` (escurecidos no dark, suavizados via `mix_color` no light).
- Raio: `radius` do Hyprland (padrão 0). Partes pequenas `min(4, radius)`; switches/knobs são os únicos redondos, e switches só
  viram pílula se `radius > 0`.
- Overrides: `OMARCHY_GTK_THEME_DIR`, `OMARCHY_GTK_ROUNDING`, `OMARCHY_GTK_REDUCE_MOTION`, `OMARCHY_GTK_FONT_FAMILY`, `OMARCHY_GTK_ICON_THEME` (aceita `OMARCHY_UI_*` como fallback).
- `bin/omarchy-gtk-apply`: também expõe `--dump-tokens` (JSON dos tokens resolvidos) e `--sync-baseline` (regenera `src/style.css`), usa escrita atômica + `flock`, filtra eventos irrelevantes no watcher, reconecta ao `.socket2.sock` do Hyprland a cada 2 s, prefere ícones simbólicos do xapp-symbolic-icons (`-gtk-icon-style: symbolic` no GTK 3/4 + `xsi-*-symbolic.svg` do hicolor antes do Adwaita em `omarchy_gtk/icons.py`), e sincroniza pastas/drives e a lupa de pesquisa (`system-search`/`edit-find` → `xsi-search`/`xsi-edit-find` em `symbolic/actions`) a partir dos SVGs instalados pelo pacote xapp-symbolic-icons: nomes `*-symbolic.svg` são symlinks (o GTK recolore), e nomes simples (`folder.svg`, `drive-harddisk.svg`, `inode-directory.svg`) são cópias pintadas com o `foreground` do tema, porque o seletor de arquivos do GTK 3 os carrega em cor cheia e um link mostraria o cinza `#2e3436` do SVG (quase invisível no escuro). O ejetar da barra lateral (`media-eject`) também vem do XSI. Fast-path por carimbo `.omarchy-gtk-icons.json` (v11, inclui a cor `fg`; remove os links de pastas Papirus de versões antigas).
- Ícones de estoque (`Gtk.STOCK_*`, `gtk-*` embutidos no libgtk) ignoram `-gtk-icon-style: symbolic`: `STOCK_ACTION_ICON_NAMES` e `STOCK_ICON_ALIASES` em `omarchy_gtk/icons.py` ganham cópias XSI pintadas em `Adwaita/{16x16,scalable}/actions`, à frente do `AdwaitaLegacy`. Ícone colorido novo num app antigo → acrescentar o nome ali.
- Limpeza de ícones só remove o que o projeto criou (`_is_generated_icon`: links para `/usr/share/icons` ou cópias com `<!-- omarchy-gtk-theme -->`) e nunca escreve num tema instalado só em `~/.local/share/icons` (`_overlay_themes`). Não voltar a apagar por nome.
- `bin/omarchy-gtk-hook` roda via symlink em `~/.config/omarchy/hooks/*.d/`: resolver `$0` com `readlink -f`. `write_if_changed` escreve através de symlinks (dotfiles). Variante de ícones por modo em `icon_theme_variant` (`-Dark`/`-dark`, `-Light`/`-light`).
- Barras de ferramentas GTK 3: o GTK desenha ícones da barra principal em 24px (`LARGE_TOOLBAR`) e ignora `gtk-icon-sizes`; `css/gtk3/10-surfaces.css` reduz o glifo com `-gtk-icon-transform: scale(0.6667)` só em `window > box:not(.dialog-vbox) > toolbar`. Limitação conhecida: o CSS não enxerga `GtkToolbar:icon-size`, então uma barra que o app põe em `SMALL_TOOLBAR` fica com ~11px.
- Popup de combo do LibreOffice (`window#gtk-combobox-popup-window`): respiro vertical `s_sm`, texto em `pop_row_pad_x` (`sm + controlPaddingX - 2`) e realce recuado `s_sm` via `box-shadow` inset, espelhando `menu`/`menuitem`; sem `:focus` (tingia a lista inteira).

## 3. Filosofia visual (ordem em que agentes mais erram)

1. Cantos vêm do Hyprland (`radius`, geralmente 0); não arredondar "porque fica bonito".
2. Controles são **vidro de foreground**, não preenchidos com accent; accent só marca o escolhido; urgent só destrutivo.
3. Uma fonte (`monospace` do fontconfig) nos tamanhos dos tokens; bold só para seleção e títulos.
4. Plano: sem sombras, sem gradientes (exceto gradiente de borda do tema).
5. Teclado primeiro: tudo focável; foco parece hover.
6. Seguir o tema ao vivo; nunca cachear cores no startup.

- Nunca hardcode de cor, raio, fonte, tamanho ou duração que um token cubra.
- Padrão visual (alinhado ao Folio / Omarchy UI):
  - Botões (`normal`, `hover`, `focus`, `checked`, `suggested-action`): sem borda (`border-color: transparent`), apenas preenchimento; `:disabled` usa `border-color: track` (`flat:disabled` sem borda) e `--disabled-opacity: 100%` no GTK 4 para evitar duplo escurecimento do Adwaita. Botões de diálogo usam `f_body` e `radius` normal.
  - Divisórias estruturais e contêineres (`headerbar`, `actionbar`, `searchbar`, `paned > separator`, `.sidebar-pane`, `placessidebar`, `frame`, `.card`, `list.boxed-list`): `1px solid track`.
  - Seleção e indicadores ativos: listas/treeviews/calendário usam `accent_fill` + texto `accent`; sidebars (`.navigation-sidebar`, `placessidebar`, `stacksidebar`) usam `accent_fill` + texto `fg` com margem horizontal; switches e caixas de check/radio seguem foreground glass neutro (`selected_fill`/`selected_text`, com acento apenas no glifo do check/radio); abas ativas usam `linear-gradient` (nunca `box-shadow: inset`, que entorta em U com `radius > 0`).
  - Inputs (`entry`, `spinbutton`, `combobox`/`dropdown`, `textview`): bordados em repouso (`b_normal` -> `b_hover` -> `b_focus`); `row.entry` (`Adw.EntryRow`) fica limpo dentro da `boxed-list` sem borda dupla.
  - Superfícies flutuantes (`popover`, `menu`, `tooltip`, `dialog.alert > sheet`): borda externa de 1px (`b_popup_thin`, `b_tip`, `b_dialog`); menus seguem o leve respiro do Folio (`padding: s_sm 0` no contêiner + `margin: 0 s_sm` nos itens, separadores de borda a borda e `popover.menu > stack > box { padding: 0; margin: -10px; }` no GTK 3); `bottom-sheet > sheet` só no topo; janelas top-level (`messagedialog.csd`, `window.messagedialog`) ficam sem borda interna (enquadradas pelo Hyprland), com `messagedialog .titlebar` opaco em `bg` para evitar faixa transparente no topo; `.inline-toolbar` usa `chrome_bg` + hairline completa e `separator` transparente. Apenas `.suggested-action` recebe fundo `accent` (não `.default`).

## 4. Arquitetura do projeto

- `omarchy_gtk/` (`tokens.py`, `css.py`, `icons.py`, `desktop.py`, `watch.py`, `cli.py`) + `bin/omarchy-gtk-apply` (entrypoint fino): gera `~/.config/gtk-4.0/omarchy.css` e `~/.config/gtk-3.0/omarchy.css`
  (`--install-hooks`, `--enable-watch`, `--disable-watch`, `--watch`, `--theme-dir`, `--rounding`, `--dump-tokens`, `--sync-baseline`, `--print-gtk4`, `--print-gtk3`,
  `--uninstall`); resolve os tokens com `resolve_state()` (paridade testada
  em 23 temas x raios 0 e 8). `bin/omarchy-gtk-hook` roda em `theme-set`/`font-set`.
- `src/theme.js`: controller vivo do showcase (GJS) com os mesmos tokens, registrado em `PRIORITY_USER + 1` para pré-visualizar fixtures/raios/fades mesmo com o tema desktop instalado; `src/style.css`: baseline Tokyo Night standalone (`bin/omarchy-gtk-apply --sync-baseline`).
- `css/{gtk4,gtk3,apps}/*.css`: templates CSS modulares por grupo de widgets e por aplicativo (`libreoffice-gtk3.css`, `xdg-portal-gtk3.css`), consumidos por `omarchy_gtk/css.py` e `src/theme.js`.
- `bin/omarchy-gtk-snap`: renderiza snapshots PNG headless do showcase via `gtk4-broadwayd` (`[--rounding N] <out.png> [page] [theme-dir]`, isolando `XDG_CONFIG_HOME` para fixtures).
- **Três geradores GTK 4 devem ficar idênticos**: Python (`generate_gtk4_css`), `theme.js` e `src/style.css`.
  Teste: `test_style_css_matches_tokyo_night_gtk4_baseline` + `gjs -m tests/test_theme.mjs`.
- Testes: `python3 tests/test_apply_parity.py -v` e `gjs -m tests/test_theme.mjs` (npm pode não estar no PATH).
- **Regra do usuário**: ao final de qualquer alteração, rodar `bin/omarchy-gtk-apply --install-hooks`.

### Armadilhas conhecidas do GTK 3 (descobertas na prática)

- O parser CSS do GTK 3 **não suporta `:focus-within`** (vira `:focus -within`): usar `:focus`.
- `Gtk.CssProvider.load_from_data(bytes)` + sinal `parsing-error(provider, section, error)`; teste valida zero erros em todas as fixtures.
- `-GtkPaned-handle-size` é depreciado (gera erro de parse): desenhar o separador `wide` com `linear-gradient` + `background-size`.
- Especificidade vence ordem: `.linked > button:not(:first-child)` (0,3,1) vence `combobox > box.linked > button` (0,2,3);
  `entry:focus + button.combo` precisa estar na regra que zera `border-left-width` (todas as variantes de estado).
- Estados (`:hover/:focus/:checked/:active/:disabled`) vazam borda do Adwaita-dark: zerar `border`/`border-image` em **todos** os estados
  (stackswitcher, tab button, spinbutton button, entry button, splitbutton).
- `border-image` gradiente só com `radius == 0`; usar `border_reserve` para não haver relayout.
- `entry progress` no GTK 3 preenche o campo: reduzir a `border-bottom: 2px solid accent`.
- `switch:disabled` herda `color` de `*:disabled`: forçar `color: transparent` (senão aparece o símbolo O/I).
- `.view`, `textview text`, `textview border`, `placessidebar.frame` precisam de regra própria (vazamento do Adwaita).
- Gradientes/`background-image` do Adwaita-dark: `background-image: none` explícito nos estados.
- Medir bordas: `Gtk.StyleContext` + `Gtk.WidgetPath` (`border-*-width`, `outline-width`) por estado; screenshots via
  `gtk3-widget-factory` + `grim -g` + Atspi (`GTK_MODULES=atk-bridge`) para trocar de página.

## 5. Como trabalhar

1. Ler `css/` (`gtk4/`, `gtk3/`, `apps/`), `bin/omarchy-gtk-apply` e `src/theme.js` antes de opinar.
2. Qualquer regra nova de CSS vai para `css/gtk4/` (mantendo `bin/omarchy-gtk-apply`, `src/theme.js` e `src/style.css` idênticos) ou para `css/gtk3/` / `css/apps/`.
3. Verificar com os testes, comparar com captura visual (mais de um tema/raio) e rodar `--install-hooks` no final.
4. Só afirmar o que foi lido no código ou observado em saída de comando.
