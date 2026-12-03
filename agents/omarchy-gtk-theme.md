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
- Há dois resolvedores equivalentes: `resolve_state()` em `omarchy_gtk/tokens.py` e `resolveFallbackState()` em `src/theme.js`.
  Ambos são validados contra `tests/fixtures/expected/*.json`.
- Estados (`[controls]`): prioridade **pressed > focus > hover-cursor > selected > normal**. Preenchimentos: normal 0.04,
  hover 0.08, selected 0.18, pressed 0.22, selection 0.35; bordas: normal 0.4, hover 0.25, selected largura 0, focus espelha hover.
  Foco **parece hover**, sem outline.
- Roles: `textDim` (dark_foreground ou foreground darker 1.5), `textFaint` (muted), `track` (foreground 0.12); `accent_fg`/`urgent_fg`/`success_fg`/`warning_fg` calculados por contraste WCAG (luminância > 0.179, padrão Folio); `knob_off`/`chevron` adaptados por `mode` (escurecidos no dark, suavizados via `mix_color` no light).
- Raio: `radius` do Hyprland (padrão 0). Partes pequenas `min(4, radius)`; switches/knobs são os únicos redondos, e switches só
  viram pílula se `radius > 0`.
- Overrides: `OMARCHY_GTK_THEME_DIR`, `OMARCHY_GTK_ROUNDING`, `OMARCHY_GTK_REDUCE_MOTION`, `OMARCHY_GTK_FONT_FAMILY`, `OMARCHY_GTK_ICON_THEME` (aceita `OMARCHY_UI_*` como fallback).
- `bin/omarchy-gtk-apply`: também expõe `--dump-tokens` (JSON dos tokens resolvidos) e `--sync-baseline` (regenera `src/style.css`), usa escrita atômica + `flock`, filtra eventos irrelevantes no watcher, reconecta ao `.socket2.sock` do Hyprland a cada 2 s, nunca para por falha de aplicação (o erro vai para o journal, sem loop de restart), espera 600 ms em eventos de arquivo do `hypr` para fundir com o `configreloaded`, só grava o `registrymodifications.xcu` do LibreOffice se ele continuar fechado e inalterado desde a leitura (perfil ilegível/não UTF-8 fica intocado), prefere ícones simbólicos do Papirus (`-gtk-icon-style: symbolic` no GTK 3/4 + Papirus symbolic antes do Adwaita em `omarchy_gtk/icons.py`), e sincroniza pastas/drives Papirus com fast-path por carimbo `.omarchy-gtk-icons.json`. O carimbo (v5) guarda o manifesto de todos os arquivos do overlay: só esses são substituídos ou removidos, e temas de ícones com `index.theme` em `~/.local/share/icons` nunca são tocados. Escritas em `gtk.css`/`settings.ini` seguem symlinks (`omarchy_gtk/fsutil.py`). `gtk-font-name` fica ancorado em 12px → 9pt (o `text-scaling-factor` do Omarchy escala o resto). `--install-hooks` e `--enable-watch` são mutuamente exclusivos; `--status` mostra o que está instalado.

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

- `omarchy_gtk/` (`tokens.py`, `css.py`, `icons.py`, `desktop.py`, `fsutil.py`, `watch.py`, `cli.py`) + `bin/omarchy-gtk-apply` (entrypoint fino): gera `~/.config/gtk-4.0/omarchy.css` e `~/.config/gtk-3.0/omarchy.css`
  (`--install-hooks`, `--enable-watch`, `--disable-watch`, `--watch`, `--theme-dir`, `--rounding`, `--dump-tokens`, `--sync-baseline`, `--print-gtk4`, `--print-gtk3`,
  `--uninstall`); resolve os tokens com `resolve_state()` (paridade testada
  em 23 temas x raios 0 e 8). `bin/omarchy-gtk-hook` roda em `theme-set`/`font-set`.
- `src/theme.js`: controller vivo do showcase (GJS) com os mesmos tokens, registrado em `PRIORITY_USER + 1` para pré-visualizar fixtures/raios/fades mesmo com o tema desktop instalado; `src/style.css`: baseline Tokyo Night standalone (`bin/omarchy-gtk-apply --sync-baseline`).
- `css/{gtk4,gtk3,apps}/*.css`: templates CSS modulares por grupo de widgets e por aplicativo (`libreoffice-gtk3.css`, `xdg-portal-gtk3.css`), consumidos por `omarchy_gtk/css.py` e `src/theme.js`.
- `css/gtk4-adwaita-vars.css`: mapeamento das cores nomeadas do libadwaita para os tokens `--om-*` (bloco `:root`), compartilhado pelos dois geradores GTK 4.
- `bin/omarchy-gtk-snap`: renderiza snapshots PNG headless do showcase via `gtk4-broadwayd` (`[--rounding N] <out.png> [page] [theme-dir]`, isolando `XDG_CONFIG_HOME` para fixtures).
- **Três geradores GTK 4 devem ficar idênticos**: Python (`generate_gtk4_css`), `theme.js` e `src/style.css`.
  Teste: `test_style_css_matches_tokyo_night_gtk4_baseline` + `gjs -m tests/test_theme.mjs`.
- Testes: `python3 tests/test_apply_parity.py -v` e `gjs -m tests/test_theme.mjs` (npm pode não estar no PATH).
- **Regra do usuário**: ao final de qualquer alteração, reaplicar no modo já instalado: ver `bin/omarchy-gtk-apply --status` e rodar
  `--enable-watch` se `Watcher` estiver instalado/ativo (reinicia o watcher com o código novo), ou `--install-hooks` se `Hooks` estiverem
  instalados. Nunca trocar de modo sem o usuário pedir: um desativa o outro.

### Armadilhas conhecidas do GTK 3 (descobertas na prática)

- O provider USER vence o Adwaita **independente da especificidade**: uma regra nossa que case com o nó anula aquela propriedade em todos os estados.
  Vazamentos vêm de nós ou propriedades que nenhuma regra nossa cobre. `tests/gtk3_color_leaks.py` (teste `Gtk3ColorLeakTests`) detecta isso
  forçando todos os estados na widget-factory real + seletor de arquivos/diálogos e acusando qualquer cor fora das geradas.
- O GTK 3 propaga `:selected` para os labels filhos e o Adwaita pinta `label:selected` de branco: manter `label:selected { color: inherit; }`.
- `GtkTreeView` desenha tree lines com `border-left-color` e grid lines com `border-top-color` (mesmo com `border: none`).
- Links: o Adwaita colore o label (`button:link > label`, `:visited`, `:hover`), não só o botão.
- libadwaita (GTK 4) escurece textos secundários com `opacity: var(--dim-opacity)` e alguns ícones com opacidade fixa; como usamos as cores
  `--om-dim`/`--om-chevron`, manter `--dim-opacity: 100%` e `opacity: 1` nesses nós (senão fica escurecido duas vezes).
- O parser CSS do GTK 3 **não suporta `:focus-within`** (vira `:focus -within`): usar `:focus`.
- `Gtk.CssProvider.load_from_data(bytes)` + sinal `parsing-error(provider, section, error)`; teste valida zero erros em todas as fixtures.
- `-GtkPaned-handle-size` é depreciado (gera erro de parse): desenhar o separador `wide` com `linear-gradient` + `background-size`.
- Especificidade vence ordem: `.linked > button:not(:first-child)` (0,3,1) vence `combobox > box.linked > button` (0,2,3);
  `entry:focus + button.combo` precisa estar na regra que zera `border-left-width` (todas as variantes de estado).
- Estados (`:hover/:focus/:checked/:active/:disabled`) vazam borda do Adwaita-dark: zerar `border`/`border-image` em **todos** os estados
  (stackswitcher, tab button, spinbutton button, entry button, splitbutton).
- `border-image` gradiente só com `radius == 0`; usar `border_reserve` para não haver relayout.
- `entry progress` no GTK 3 preenche o campo: reduzir a `border-bottom: 2px solid accent`.
- O toplevel de menus/combos (`window.background.popup.csd`) pinta `bg` em retângulo: com `radius > 0` aparecia um quadrado fora do canto arredondado do `menu`. Manter `window.popup.csd` (e `window#gtk-combobox-popup-window.csd`) transparentes e `background-clip: border-box` no `menu` e no `scrolledwindow` do combo do LibreOffice, para a borda translúcida manter a cor com `radius == 0`.
- Grupos `.linked` horizontais ficam separados por `s_xxs`. Grupos verticais de **botões** formam um bloco único, como no Adwaita (decisão do
  usuário): sem vão entre os botões e só os cantos de fora arredondados. Grupos verticais de campos, spins e combos mantêm o `s_xxs`,
  porque a borda deles é sempre visível e ficaria dupla. `stackswitcher`/`viewswitcher` verticais também ficam fora do bloco: são desenhados
  como abas (`50-lists-navigation.css`), com o raio de aba e o vão `s_xxs`.
    - As larguras de borda ficam reservadas em todos os botões, para que uma mudança de estado não mude o layout. A borda de um botão ativo
      é transparente, então a divisória é a borda do vizinho que tiver uma. Só dois desativados empilhados desenhariam duas linhas, e por
      isso o de baixo esconde a de cima (`button:disabled + button:disabled`).
    - Não sobrepor os botões: duas bordas translúcidas sobrepostas desenham uma linha mais clara, que parece dupla. Não zerar a borda de
      cima: um desativado abaixo de um ativo ficava aberto em cima, e o layout mudava 1px conforme o estado.
    - Um `button` logo depois do grupo (`.linked.vertical + button`) ganha `margin-top: s_sm`: no `gtk3-widget-factory` a coluna
      recortar/copiar/colar + Excluir não tem `spacing` nem folga, e o Excluir encostava no grupo.
    - Botão ativo é só preenchimento e desativado é só contorno, também dentro do grupo (decisão do usuário).
- Movimento, portado do `omarchy-ui`: `motion` tem `fast`/`press`/`theme`/`easeOut`/`ease` nominais, como o JSON canônico dele
  (`reduceMotion` não zera os tokens; zera onde são usados). Mudanças de estado recolorem em `motion_fast` (120 ms, `easeOut`) só nas
  propriedades de cor de `button`, `entry`, `spinbutton`, check/radio, `row`, abas e o knob do `scale` (em `00-base.css`); geometria (knob
  do switch, scrollbars) mantém as transições do Adwaita. Com `reduceMotion`, `motion_fast` é 0 e `gtk-enable-animations`/GNOME
  `enable-animations` ficam desligados. O app de demonstração (`src/theme.js`) mantém o próprio fade de troca de tema; o `gtk.css`
  global não tem como esmaecer (o omarchy-ui reescreve o CSS a cada quadro, dentro do app).
- `button.suggested-action` continua preenchido com o `accent` (decisão do usuário), embora o omarchy-ui use a película `selected` em
  cor de texto. Não "corrigir" para o estilo do omarchy-ui.
- `test_tokens_match_omarchy_ui_resolver` compara todos os tokens em comum com o CLI `omarchy-theme` do omarchy-ui (`$OMARCHY_UI_THEME_CLI`,
  `PATH` ou `../omarchy-ui/target/release`), em todas as fixtures, raio 0/8, com e sem movimento reduzido; é pulado sem o CLI. Uma
  diferença ali quer dizer que o upstream mudou uma regra de token: portar a regra, não ajustar o teste.
- `switch:disabled` herda `color` de `*:disabled`: forçar `color: transparent` (senão aparece o símbolo O/I).
- `.view`, `textview text`, `textview border`, `placessidebar.frame` precisam de regra própria (vazamento do Adwaita).
- Gradientes/`background-image` do Adwaita-dark: `background-image: none` explícito nos estados.
- Medir bordas: `Gtk.StyleContext` + `Gtk.WidgetPath` (`border-*-width`, `outline-width`) por estado; screenshots via
  `gtk3-widget-factory` + `grim -g` + Atspi (`GTK_MODULES=atk-bridge`) para trocar de página.

## 5. Como trabalhar

1. Ler `css/` (`gtk4/`, `gtk3/`, `apps/`), `bin/omarchy-gtk-apply` e `src/theme.js` antes de opinar.
2. Qualquer regra nova de CSS vai para `css/gtk4/` (mantendo `bin/omarchy-gtk-apply`, `src/theme.js` e `src/style.css` idênticos) ou para `css/gtk3/` / `css/apps/`.
3. Verificar com os testes, comparar com captura visual (mais de um tema/raio) e reaplicar no modo instalado no final (`--enable-watch` ou `--install-hooks`, conforme `--status`).
4. Só afirmar o que foi lido no código ou observado em saída de comando.
