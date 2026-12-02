# Agente: libreoffice-gtk3

Especialista em **como o LibreOffice (plugin VCL `gtk3`) é desenhado** e em como manter o tema gerado por
`bin/omarchy-gtk-apply` (`~/.config/gtk-3.0/omarchy.css`) correto nele.
Complementa [omarchy-gtk-theme.md](omarchy-gtk-theme.md) (regras gerais de GTK 3/4 do projeto).

> Origem dos fatos: **[local]** = observado nesta máquina (binários, env, CSS gerado);
> **[doc]** = documentação pública do LibreOffice/TDF e GTK; **[fonte]** = código do LibreOffice (`LibreOffice/core`, master,
> conferido em 2026-11-30 contra o LO 26.8 instalado); **[inferido]** = dedução, validar com o GTK Inspector.
> A documentação oficial sobre estilização do plugin gtk3 é escassa: não afirmar mais do que isto sem verificar.

## 1. Papel

- Diagnosticar e corrigir aparência do LibreOffice (barras, menus, sidebar, diálogos, notebooks, campos) sob o tema Omarchy.
- Escrever regras apenas nos templates GTK 3 (`css/gtk3/*.css` ou `css/apps/libreoffice-gtk3.css`, com contexto em `omarchy_gtk/css.py`); nunca editar `~/.config/gtk-3.0/omarchy.css` à mão
  (é regenerado pelo hook `theme-set`/`font-set`).
- Idioma: português, conciso, links `file://` clicáveis.

## 2. Fatos sobre o ambiente

- **[local]** `SAL_USE_VCLPLUGIN=gtk3` já está definido no ambiente do usuário.
- **[local]** Plugins instalados em `/usr/lib/libreoffice/program/`: `libvclplug_genlo.so`, `gtk3lo`, `gtk4lo`, `kf6lo`, `qt6lo`.
  O `gtk4lo` existe, mas **o tema alvo do LibreOffice é o GTK 3** (`~/.config/gtk-3.0/gtk.css` -> `@import "omarchy.css"`).
- **[fonte `vcl/source/app/salplug.cxx`]** `SAL_USE_VCLPLUGIN` escolhe o plugin e é lido com `rtl::Bootstrap::get` (variável de
  ambiente ou `soffice -env:SAL_USE_VCLPLUGIN=…`). Nomes: `gen`, `gtk3`, `gtk4`, `kf5`, `kf6`, `qt5`, `qt6`, `gtk3_kde5`, `svp` (headless);
  `kde5` é apelido de `kf5`. Sem a variável, a autodetecção tenta `kf6`/`kf5`/`gtk3_kde5`/`gtk3`/`gen` conforme o desktop (nunca `gtk4`).
- **[fonte `vcl/source/app/svapp.cxx`]** Confirmar o plugin ativo em _Ajuda > Sobre_: a linha **`VCL: gtk3`** é o plugin (toolkit);
  **`UI render:`** é o renderizador (padrão ou Skia), não o plugin.
- **[local]** Variáveis lidas pelo plugin gtk3: `SAL_FORCEDPI`, `SAL_NO_MOUSEGRABS`, `SAL_IGNOREXERRORS`, `SAL_NO_XINITTHREADS`.
  `SAL_FORCEDPI` altera o DPI e portanto as métricas em px do tema.
- **[doc]** Tema/estilo vêm do GTK normal: `GTK_THEME`, `~/.config/gtk-3.0/{gtk.css,settings.ini}`; o GTK Inspector abre com
  `GTK_DEBUG=interactive soffice` (ou `GTK_DEBUG=interactive libreoffice`).
- **[local]** Hyprland roda no Wayland; o plugin gtk3 usa o backend GTK do compositor (testar também com `GDK_BACKEND=x11` se algo só
  falhar no Wayland).

## 3. Como o plugin gtk3 desenha

- **[inferido, strings de `libvclplug_gtk3lo.so`]** Controles "nativos" do VCL (botão, check, radio, campo, spin, combobox,
  scrollbar, progressbar, notebook, treeview, toolbar, menuitem, frame, separador, setas) são pintados com `GtkStyleContext` /
  `gtk_render_*` sobre **nós CSS GTK 3 padrão**: `window`, `button`, `entry`, `spinbutton`, `combobox`, `check`/`checkbutton`,
  `radio`/`radiobutton`, `scrollbar`, `progressbar`, `notebook`, `treeview`, `toolbar`, `menuitem`, `frame`, `arrow`.
  Portanto o CSS do tema afeta o desenho; **o que o LibreOffice desenha por conta própria (documento, régua, miniaturas) não muda**.
- **[local]** O plugin carrega CSS próprio via `gtk_css_provider_new/load_from_data`. Há trechos embutidos, entre eles um
  `.background { background-color: #… }` e um bloco que zera completamente `popover` (`opacity: 0; border/padding/margin: 0`).
  **[inferido]** Esse bloco é para um widget auxiliar invisível (a finalidade não foi localizada no fonte); **não depender de
  `popover` para aparência dos menus do LO** e não achar que o tema "falhou" nesse widget.
- **[fonte `vcl/unx/gtk3/gtkdata.cxx`, `CreateStyleProvider()`]** O provider embutido também define: `button.small-button`,
  `toolbar.small-button button`, `box.small-button button` sem padding/min-size (botões pequenos, ex. _Exibir > Fontes de dados_);
  `combobox.novertpad *.combo, box#combobox.novertpad *.combo` sem padding vertical (tdf#161662); e
  `notebook.overflow > header.top > tabs > tab:checked { opacity: 0 }` (esconde a aba ativa indesejada dos notebooks de dois andares, tdf#122623).
  São as regras que `omarchy-libreoffice.css` restaura (seção 8).
- **[doc]** Diálogos e a sidebar do LibreOffice usam o sistema `weld` (arquivos `.ui` do GtkBuilder) sobre widgets GTK reais, então
  `GtkComboBox`, `GtkTreeView`, `GtkNotebook`, `GtkSpinButton`, etc. recebem o CSS do tema normalmente.
- **[doc]** Barras de ferramentas e menus do LibreOffice dependem do modo de UI (`Ver > Barra de ferramentas`, variantes
  _Padrão/Compacta/Aba/Grupada_), então a hierarquia de nós varia — **sempre inspecionar o nó real antes de escrever seletor**.

## 4. Regras do tema (herdadas do projeto, críticas no LibreOffice)

1. Parser CSS do GTK 3: **sem `:focus-within`** (usar `:focus`); sem `-GtkPaned-handle-size`; erro de parse invalida a regra
   inteira. Validar com `parsing-error` (os testes já checam zero erros).
2. **Especificidade vence ordem.** `.linked > button:not(:first-child)` (0,3,1) vence `combobox > box.linked > button` (0,2,3).
   Em combobox com entry, zerar `border-left-width` do `button.combo` em **todos** os estados (`:hover/:focus/:checked/:active/:disabled`).
3. Zerar `border` / `border-image` / `background-image` em todos os estados de botão, abas, spinbutton, entry-button: o Adwaita
   (claro ou escuro) vaza borda e gradiente.
4. Reservar a maior borda usada por qualquer estado (`border_reserve`) para o controle **não mudar de tamanho** ao passar o mouse
   — crítico no LO, que cacheia o layout dos diálogos e recorta (clip) o desenho.
5. `border-image` com gradiente só quando `radius == 0`.
6. `switch:disabled` herda `color` de `*:disabled`: forçar `color: transparent`.
7. `entry progress` preenche o campo no GTK 3: reduzir a `border-bottom: 2px solid <accent>`.
8. `.view`, `textview text`, `placessidebar.frame` precisam de regra própria (senão a área branca do Adwaita aparece nos diálogos
   de abrir/salvar).
9. Cores sempre dos tokens do tema (`--om-*` equivalentes no CSS GTK 3 gerado); nunca hex fixo novo.
10. Qualquer correção para o LibreOffice **não pode quebrar** os outros apps GTK 3: restringir por nó/estado, nunca por
    `window.soffice` (o nome de classe do toplevel não é garantia **[inferido]**).

## 5. Fluxo de diagnóstico

1. Abrir com Inspector: `GTK_DEBUG=interactive SAL_USE_VCLPLUGIN=gtk3 soffice --writer`.
2. Com o seletor (picker), anotar: nome do nó, classes (`.linked`, `.combo`, `.flat`, `.image-button`…), estado e ancestrais.
3. Testar a regra na aba **CSS** do Inspector, depois portar para `css/apps/libreoffice-gtk3.css` (ou `css/gtk3/`) e `bin/omarchy-gtk-apply`.
4. Reproduzir sem o LO quando possível: script GJS GTK 3 com `Gtk.OffscreenWindow`, `Gtk.CssProvider` carregando
   `~/.config/gtk-3.0/omarchy.css`, `get_pixbuf()` e zoom 4–8× (nearest) para medir bordas; forçar estados com
   `set_state_flags(Gtk.StateFlags.PRELIGHT, false)` e `grab_focus()`; percorrer filhos de `GtkComboBox` com `forall`.
5. Reabrir o LO (CSS é lido na inicialização; trocar tema pode exigir reiniciar o app).

## 6. Verificação obrigatória após mudar algo

```bash
cd omarchy-gtk-theme
npm test                                  # paridade, parse GTK 3, vazamento de cores (inclui diálogos do LO) e testes GJS
bin/omarchy-gtk-apply --status            # regra do usuário: ao final, reaplicar no modo instalado:
bin/omarchy-gtk-apply --enable-watch      # se o watcher estiver ativo (ou --install-hooks se forem os hooks)
```

Varredura completa dos diálogos do LO (1.200+ `.ui`, alguns minutos; o teste unitário cobre só uma amostra):

```bash
bin/omarchy-gtk-apply --print-gtk3 > /tmp/g3.css   # ou o CSS completo gtk3 + libreoffice + portal
broadwayd :78 & XDG_CONFIG_HOME=$(mktemp -d) GDK_BACKEND=broadway BROADWAY_DISPLAY=:78 \
  python3 -I tests/gtk3_color_leaks.py --libreoffice /tmp/g3.css dark $(find /usr/lib/libreoffice/share/config/soffice.cfg -name '*.ui')
```

## 7. Limites

- Não editar arquivos do LibreOffice em `/usr/lib/libreoffice`. No perfil do usuário, só as duas chaves da Central de início (seção 9), já autorizadas.
- Não afirmar nome de nó/classe do LibreOffice sem tê-lo visto no Inspector ou em saída de comando.
- Sem resolvedor de tema novo: tokens vêm de `resolve_state()`.

## 8. Add-on CSS do LibreOffice (implementado)

- `generate_libreoffice_css(state)` em `omarchy_gtk/css.py` gera `~/.config/gtk-3.0/omarchy-libreoffice.css`, importado por
  `gtk-3.0/gtk.css` **depois** de `omarchy.css` (só GTK 3; GTK 4 não é afetado). `--uninstall` remove o arquivo.
- Cobre o que os `.ui` do LibreOffice usam e as regras genéricas não cobrem: `toolbutton > button` fora de `toolbar` (a
  `sfxlo-NotebookbarToolBox` da notebookbar é um contêiner próprio), `GtkMenuToolButton` (botão + seta), altura de combo/entry/spin em toolbar e `box#combobox` (cabeçalhos de `treeview`, `expander`, `dialog buttonbox` e ícones de `menuitem` ficam centralizados em `css/gtk3/` sem sobrescrever outros apps GTK 3).
- Classes próprias do LO nos `.ui`: `priority-N` (notebookbar) e widgets `sfxlo-*`; não têm estilo GTK dedicado.
- Teste: `tests/test_apply_parity.py` valida zero erros de parse do add-on em todas as fixtures.
- **`vcl/ui/combobox.ui`:** os combos do LibreOffice (como fonte e tamanho) não usam o nó `combobox` do GTK, e sim `GtkBox` com `name="combobox"` (`box#combobox.linked`) contendo `entry.combo` + `button.combo` (`GtkToggleButton`) + `image#arrow`, e popup `window#gtk-combobox-popup-window`. Por isso `omarchy-libreoffice.css` espelha as regras de `combobox` para `box#combobox` (incluindo `border-left-width: 0` em todos os estados de `entry + button.combo`, `track` em `:disabled` e padding horizontal compacto em `toolbar box#combobox`).
- **Barras e frames de opções:** `toolbar` mantém a hairline inferior (`border-bottom: 1px solid track`, com `menubar` sem borda para evitar linha parcial junto ao botão `✕` do `GtkSalMenu`); seções com `GtkFrame` `shadow-type="none"` usam `frame > border.flat` em `css/gtk3/10-surfaces.css` para não desenhar caixas apertadas em volta dos diálogos de Opções.
- **`HighlightColor` / `HighlightTextColor` (Calc cabeçalhos ativos e seleções VCL):** **[local]** `GtkSalGraphics::updateSettings()` em `libvclplug_gtk3lo.so` consulta um `GtkWidgetPath` sintético (`gtk_widget_path_append_type(GTK_TYPE_TEXT_VIEW)` + classe `.view`, **sem** `object_name`, em `GTK_STATE_FLAG_SELECTED`) e descarta o canal alfa em `style_context_get_background_color()`. Se cair na regra genérica `.view:selected` (`accent_fill` + `accent`), vira `accent` opaco sobre `accent` opaco (texto invisível nos cabeçalhos de linha/coluna ativos do Calc). Por isso `libreoffice-gtk3.css` define `GtkTextView.view:selected, GtkTextView.view:focus:selected { background-color: {{highlight_bg}}; color: {{fg}}; }` (visual dos menus, ver seção 11) sem afetar `treeview.view:selected` nem `textview text selection`. O mesmo contexto em estado `NORMAL` define `FieldColor` (`field_bg`, pré-mistura opaca de `normal_fill` sobre `bg` para igualar a linha de entrada do Calc e o editor do Math ao `entry`) e em `INSENSITIVE` define `DarkShadowColor` (`dark_shadow`, suavizando as alças de `SplitWindow` no Math/Calc).
- **Linha de entrada do Calc (`inputbar.ui`) e classes internas do LO:** `omarchy-libreoffice.css` restaura no final do arquivo as regras embutidas do `libvclplug_gtk3lo.so` que `PRIORITY_USER` sobrescrevia (`button.small-button` incluindo `.flat`/`:disabled`, `toolbar.small-button`, `combobox.novertpad`, `notebook.overflow`), zera `min-height`/`min-width` do slider em `scrolledwindow#monoborder scrollbar` (evitando que o `GtkScrolledWindow` estoure a altura de linha única do `ScInputBarGroup` e corte a borda inferior) e estiliza `scrolledwindow#monoborder.frame` com `field_bg` + `b_normal`/`b_hover`/`b_focus` para alinhar ao combobox `A1` sem halo interno. Toolbars inline da Sidebar (`toolbar.small-button`, `scrolledwindow viewport toolbar`) ficam sem borda/padding, `button.image-button.popup:not(.small-button)` alinha o `⋮` do Start Center ao `cbFilter` sem quebrar `hfmenubutton.ui`, o popup `window#gtk-combobox-popup-window treeview.view` evita `:focus` (que tingia toda a lista), `box#combobox` usa `b_normal`/`b_hover`/`b_focus` completos (com `border-image: none` em `:disabled`), e ícones desabilitados em `toolbutton` recebem `opacity: 0.4`.

- **Janelas de item (`InterimItemWindow`) em barras e notebookbar:** **[local, sondagem CSS no LO 26.8]** o conteúdo do `.ui` fica dentro de
  `widget > scrolledwindow > viewport > grid > <raiz do .ui>` (o `widget` sem nome é o recorte do plugin gtk3). O LO pinta esse `viewport`
  com a cor de diálogo, o que gerava blocos escuros atrás dos ícones dos campos de recuo (`svx/ui/paralrspacing.ui`, aba Leiaute do Writer)
  sobre a cor da notebookbar. `widget > scrolledwindow > viewport { background-color: transparent; }` deixa o fundo do VCL aparecer.
  Os campos continuam sobre o fundo da janela (decisão do usuário): `box#combobox`/`box#combobox.linked` nesse caminho recebem `bg_opaque`
  atrás de entry + botão, e `spinbutton` recebe os preenchimentos pré-misturados (`field_bg`, `hover_opaque`, `focus_opaque`).
  Essas regras levam o `> grid` do caminho (`widget > scrolledwindow > viewport > grid …`): `widget` é o nó de qualquer widget sem nome
  CSS próprio (`GtkFixed`, `GtkDrawingArea`) e o arquivo vale para todos os apps GTK 3. Só o `viewport` transparente fica sem o `grid`,
  porque o tema base não pinta `viewport`.
- **Caixa de nome do Calc (`modules/scalc/ui/posbox.ui`):** **[fonte `sc/source/ui/app/inputwin.cxx`]** a linha de entrada tem altura fixa
  (`ScTextWndGroup::GetPixelHeightForLines` = altura do texto + 7 px; padding no `monoborder` é recortado). A caixa de nome usa a altura natural
  do combo (`entry_h`) e ficava mais alta. A raiz `PosBox` é a única vertical (`grid > box.vertical > box#combobox`; as caixas de fonte são
  horizontais), então a regra zera `min-height`/padding vertical do `entry` e do `button.combo` nela (`min-height: lo_posbox_h` = altura da linha + 5, a mesma fórmula do LO; a altura natural do texto encolhe ~2 px quando o GTK 3 desenha em escala 2 nos monitores 1,25).
- **Botões de expandir/recolher da linha de entrada do Calc (`inputbar.ui` `down`/`up`, `.small-button` filhos do grid raiz `InputBar`):**
  **[local, sondagem]** o LO zera o `border-width` deles acima da prioridade USER (fundo e `box-shadow` do tema pegam; borda, mesmo 3px, não).
  A caixa é desenhada com `box-shadow: inset 0 0 0 {{bw}}px` nas cores de borda do tema (`bc_normal`/`bc_hover`/`bc_focus`) e `field_bg`;
  seletor `widget > scrolledwindow > viewport > grid > grid > button.small-button` (único `.ui` com small-buttons no grid raiz).
  O LO também ignora `padding`/`min-width` do botão: a largura (igual ao botão de seta da caixa de nome) vem da margem do `image` interno
  (`lo_expand_ml`/`lo_expand_mr` = padding do `button.combo` + borda; seletor de descendente, o ícone não é filho direto).
- **Linha de entrada unida ao botão de expandir (como a caixa de nome):** **[fonte `sc/source/ui/app/inputwin.cxx` `NumLinesChanged`]**
  expandir só troca qual botão está visível (`down` <-> `up`, ambos com a altura de 1 linha). Nada que o CSS distinga: sem nome,
  classe nem tamanho novos. Seletores estruturais também não servem: conferido no LO, o botão visível é `:first-child` nos dois
  estados, porque os irmãos escondidos são ignorados. Um desenho único serve aos dois estados (escolha do usuário):
    - O campo (`grid > grid > box > scrolledwindow#monoborder`, também com `.frame`, que senão vence por especificidade) tem o lado
      direito reto.
    - O botão tem borda completa, cantos `0 R R 0` e `margin-left: -lo_join_overlap` (= 1px do `column_spacing` + borda), então a borda
      esquerda dele cai sobre a borda direita do campo e vira uma divisória única. A margem precisa de uma regra com
      `button.small-button.flat`, porque o `margin: 0` restaurado do LO no fim do arquivo vence o seletor sem `.flat`.
    - Recolhido, fica igual à caixa de nome. Expandido, o botão é uma aba no topo e a borda do campo desce reta a partir da divisória.
      O canto inferior direito do campo fica reto.
    - Não use sobreposição maior (por exemplo, o raio, para cobrir um canto inferior direito arredondado): expandido, ela vira um degrau
      entre a divisória e a borda do campo, e o slider cai embaixo do botão.
    - O `box` `background` em volta do campo é pintado quadrado na cor do campo pelo LO, com um provider de
      `background-color` próprio do widget. Sem raio, os cantos dele vazam para fora da curva da borda como quadradinhos claros. Por isso
      ele recebe a mesma forma do campo (`R 0 0 R`). Afastar o conteúdo com `padding` no `viewport` não adianta: quem vaza é essa caixa,
      não a área de desenho. O seletor é `grid > grid > button.small-button ~ box`, e não `grid > grid > box`, que pegaria qualquer
      caixa de outros `.ui` de barra. Ele depende de um botão visível antes da caixa: o LO sempre mostra um dos dois, e o probe mostra o
      `down`.
    - Com o mouse sobre o campo expandido, o LO mostra a barra de rolagem vertical na altura inteira mesmo sem nada para rolar. O slider
      de `scrolledwindow#monoborder` recebe `margin: lo_slider_inset bw` (a horizontal, `bw lo_slider_inset`; `lo_slider_inset` = raio, mínimo 2px), para não grudar na borda nem passar pelos cantos
      arredondados. Recolhido, o campo não muda de altura.
    - Os fundos de hover e de pressionado do botão são opacos (`hover_opaque`, `pressed_opaque`): ele cobre a borda do campo, que
      apareceria através do `hover_fill` translúcido como linha dupla.
- **Separador das listas de combo (caixa de nome: Gerenciar nomes | intervalos):** `gtk_render_line` usa a `color` de
  `treeview.view.separator`, que herdava o texto do popup (linha branca). Fica em `track`. A altura do separador vem do LO
  (`get_popup_height` conta-o como linha inteira), então sobra espaço; a linha fica centrada nele.
- **Teste de regressão desses seletores:** como dependem da hierarquia interna do plugin gtk3 (`widget > scrolledwindow > viewport > grid`)
  e da estrutura dos `.ui` (`posbox.ui`, `inputbar.ui`, `paralrspacing.ui`, `fontnamebox.ui`), `LibreOfficeInterimWindowTests`
  (`tests/gtk3_lo_interim.py`) monta os `.ui` reais dentro dessa hierarquia, troca cada `GtkComboBox` pelo `box#combobox` de
  `vcl/ui/combobox.ui` (como o `GtkInstanceComboBox`) e compara altura, padding, margens e cores com `css.libreoffice_context()`.
  Se o LO mudar a estrutura, o teste falha em vez de a regressão passar despercebida.
- **Testar no LO sem tocar na área de trabalho:** `sway` headless (`WLR_BACKENDS=headless`), `soffice --accept=pipe,...`, trocar abas da
  notebookbar pela UITest (`org.libreoffice.uitest.UITest`, objeto `ContextContainer`, ação `SELECT` com `POS`) e capturar com `grim`.
  Sondar nós dando cores diferentes a seletores numa cópia de `gtk-3.0` via `XDG_CONFIG_HOME`.

## 9. Central de início (perfil do LibreOffice, não CSS)

- **[local `share/registry/main.xcd` + fonte `sfx2/source/control/recentdocsview.cxx`, `UpdateColors()`]** A área de miniaturas/documentos
  recentes da Central de início é pintada com `StartCenterThumbnailsBackgroundColor` / `StartCenterThumbnailsTextColor`
  (`/org.openoffice.Office.Common/Help/StartCenter`, `xs:int`, padrão `#666666` / `#eeeeee`), que o CSS GTK não alcança.
- `omarchy_gtk/libreoffice.py` grava essas duas chaves em `~/.config/libreoffice/4/user/registrymodifications.xcu` com `background`/`foreground`
  da paleta, **só com o LibreOffice fechado** (ele regrava o arquivo ao sair). `.lock` + processo `soffice.bin` = aberto; `.lock` órfão é ignorado.
- Backup único em `registrymodifications.xcu.omarchy-gtk.bak`; o que foi gravado fica em `$XDG_STATE_HOME/omarchy-gtk/libreoffice-startcenter.json`.
  `--uninstall` remove só as chaves que ainda têm o valor gravado pela ferramenta. `--status` mostra a linha `LO colors`.
- O watcher observa o diretório do perfil e reaplica quando o `.lock` some (LO fechou), então uma troca de tema com o LO aberto é aplicada ao fechar.
- **Limite [fonte `include/sfx2/thumbnailviewitem.hxx`, `thumbnailviewitem.cxx`]:** o realce das miniaturas (seleção e hover) tem raio fixo de
  5 px (`THUMBNAILVIEW_ITEM_CORNER = 5`) e não segue o `radius` do tema. As cores vêm de `HighlightColor`; o hover usa **75% de transparência
  (25% opaco)**: fixo em `recentdocsview.cxx` (`mfHighlightTransparence = 0.75`) e, nas demais `ThumbnailView`, `TransparentSelectionPercent` (padrão 75).

## 10. Barra lateral: títulos de painel

- **[local + fonte `sfx2/source/sidebar/Theme.cxx`]** `Color_PanelTitleBarBackground` = `DialogColor` com `DecreaseLuminance(15)`, aplicado à caixa `titlebar` de
  `sfx/ui/panel.ui` por um provider de prioridade APPLICATION, o que gerava uma faixa escura atrás de "Caractere", "Parágrafo" etc.
  `grid > scrolledwindow > viewport > box > box > box:first-child { background-color: transparent; }` (prioridade USER) remove a faixa. Essa regra
  só torna transparente, então é inofensiva em outros apps GTK 3.

## 11. Seleção e popups iguais aos menus

- **[fonte `vcl/unx/gtk3/salnativewidgets-gtk.cxx`]** `HighlightColor`, `AccentColor`, `MenuHighlightColor`, `ListBoxWindowHighlightColor` e
  `HighlightTextColor` saem todos de `GtkTextView.view:selected`. Onde aparecem:
    - Cabeçalhos ativos do Calc: `sc/source/ui/view/hdrcont.cxx` usa `svtools::CALCCELLFOCUS`, cujo padrão automático é `AccentColor`
      (`svtools/source/config/colorcfg.cxx`, `GetDefaultColor`). Se o usuário fixou uma cor em _Ferramentas > Opções > Cores da aplicação_, ela vence o tema.
    - Miniaturas da Central de início (seção 9).
    - Pré-visualizações de estilos e fontes (`svtools/source/control/ctrlbox.cxx`, `DrawPreview`): o item selecionado usa `HighlightTextColor` no texto;
      o fundo do realce é pintado pelo widget.
    - Seleção no documento (`svtools/source/config/optionsdrawinglayer.cxx`): `HighlightColor` com `TransparentSelectionPercent` (padrão 75% de
      transparência, ou seja 25% opaco, limitado a 10–90) e luminância limitada por `SelectionMaximumLuminancePercent` (padrão 70).
- Decisão do usuário: **tudo no visual dos menus**. `highlight_bg` é o `accent` a 18% pré-misturado sobre `bg` (o LO descarta o alfa), com texto `fg`.
  O custo aceito é que a seleção de texto no documento fica cinza-azulada sobre a página branca. Não voltar a usar `accent` sólido + `accent_fg`.
- **Popups de combo (`window#gtk-combobox-popup-window`) espelham `menu`/`menuitem`:** linhas de `popupRowHeight`, texto no recuo do menuitem
  (`sm + controlPaddingX`, menos os 2px de `xpad`), hover e seleção `accent_fill` + `popup_fg` sem negrito, realce recuado `sm` via `box-shadow` inset
  (linhas de treeview não têm margin) e respiro vertical na lista. **Exceção, decisão do usuário: o fundo da lista é `field_bg`, não o do
  menu.** **[fonte `svtools/source/control/ctrlbox.cxx`, `FontNameBox::CachePreview`]** A caixa de fontes guarda cada prévia não selecionada
  num `VirtualDevice` preenchido com `FieldColor` opaco, que o plugin gtk3 lê de `GtkTextView.view`. Sobre o fundo do menu, cada nome
  aparecia dentro de uma caixa. Não mude o `FieldColor` para resolver isso: ele também pinta a linha de entrada do Calc e as prévias de
  linha e borda. O teste compara o fundo da lista com o `FieldColor`.
- **[fonte `vcl/unx/gtk3/gtkinst.cxx`, `GtkInstanceComboBox::get_popup_height` + `get_height_rows`]** O LO dimensiona o popup como
  `linhas × altura do renderer + vertical-separator × (linhas + 1)` (`get_height_rows`, só GTK 3). A altura do renderer é a maior
  `gtk_cell_renderer_get_preferred_height` das colunas (`get_height_row`) e o separador é a style property `-GtkTreeView-vertical-separator`
  (padrão 2, `get_height_row_separator`). O tamanho é aplicado com `gtk_widget_set_size_request` em `menu_toggled()`; o número de linhas é limitado
  por `GetListBoxMaximumLineCount()`. Padding de célula no CSS **não** entra nessa conta e faz aparecer barra de rolagem até com 3 itens. Por isso a
  altura da linha vem de `-GtkTreeView-vertical-separator` (`_popup_row_spacing` em `css.py`), e o respiro da lista (`padding` do `scrolledwindow`) mais
  a borda de 1px cabem no separador extra.

## 12. Desenho nativo do VCL e cores do sistema (caminhos sintéticos)

- **[fonte `vcl/unx/gtk3/salnativewidgets-gtk.cxx`]** Fora dos diálogos `weld`, o LO desenha os controles nativos (botões, checks, radios,
  campos, combos/listboxes, spin, barras de rolagem, progresso, notebook/abas, frames, separadores, menus e barra de menus, cabeçalho de
  lista) com `gtk_render_background/frame/check/option/arrow` sobre **contextos de caminho sintético** (`createStyleContext`): um
  `GtkWidgetPath` montado com tipos + nomes de nó, sem a hierarquia real de widgets, com pai = o toplevel. Barra de ferramentas, botão de
  ferramenta, `GtkTextView`, separadores e o botão de cabeçalho de árvore são widgets reais num `GtkFixed`.
- **[fonte, `updateSettings`]** As cores do sistema (`StyleSettings`) são lidas desses contextos com o **alfa descartado** (`getColor()`):
  janela (`window.background`: fundo, texto, fonte; `PRELIGHT` para textos de hover), `GtkTextView.view` (seleção, campo, `DarkShadowColor`),
  dica (`GtkWindow.tooltip > GtkLabel.label`), `menu`/`menubar`/`menuitem` e o `label` do item, botão de link (`LINK`/`VISITED`), `label` da aba
  (`NORMAL`/`PRELIGHT`/`CHECKED`) e o botão de ferramenta. Cor translúcida sem regra opaca vira preto (alfa 0) ou fica sólida.
- **Seletores:** caminhos montados só com tipos (dica, `GtkTextView`) **não têm nome de nó CSS**: só casam seletores por **nome de tipo**
  (`GtkWindow.tooltip > GtkLabel`, `GtkTextView.view`). Os demais têm nome de nó e casam com seletores normais (`notebook > header > tabs > tab`).
  O LO guarda/restaura só o **estado** (não chama `gtk_style_context_save`).
- **Regras em `omarchy-libreoffice.css`:** `GtkWindow.tooltip > GtkLabel` (`HelpColor`/`HelpTextColor` opacos: as dicas desenhadas pelo VCL
  ficavam com fundo preto), `notebook > header > tabs > tab > label:hover/:checked` (`TabRolloverTextColor` = `fg`, `TabHighlightTextColor` =
  `selected_text`, como as abas GTK; usados pelo `TabControl` do VCL, ex. notebookbar _Abas_) e `menubar:selected` (`MenuBarRolloverColor`
  opaco, nunca aplicado a um `GtkMenuBar` real). `TabTextColor` (abas inativas) segue `dim`, como as abas GTK.
- **Estado só no nó:** o LO aplica o estado (`INSENSITIVE`, `CHECKED`…) apenas no contexto que desenha, sem estado nos ancestrais.
  Regras que dependem do ancestral (`menuitem:disabled check`, `progressbar:disabled progress`) precisam também da forma com o estado no
  próprio nó (`menuitem check:disabled`, `progress:disabled`); num app GTK real o estado se propaga aos filhos, então é equivalente.
- **Transições:** os contextos de widget real (botão de ferramenta, cabeçalho de árvore, `GtkTextView`) animam as transições CSS do Adwaita;
  ao medir, desligar `gtk-enable-animations` para ler o valor final (senão aparecem quadros intermediários e estados "presos").
- **Galeria:** `tests/gtk3_vcl_gallery.py <css> <dark|light> <out.png>` desenha cada parte nativa em cada estado com os mesmos `gtk_render_*` do
  `drawNativeControl`; usar para revisar visualmente antes/depois de mexer no CSS.
- **Abas inativas:** `tab_text` / `--om-tab-text` (`legible_text` em `tokens.py` e `legibleText` em `theme.js`) é o `dim` do tema levado em
  direção ao `fg` em passos de 5% até 4,5:1 sobre `bg`; temas cujo `dim` já é legível ficam iguais. Vale para abas GTK 3/4, stack/view switchers e
  o `TabTextColor` do VCL.
- **Linha dupla em listas com moldura + separador** (`svx/ui/colorwindow.ui`, paletas de cor): `scrolledwindow.frame + separator.horizontal` fica
  transparente (a moldura já divide). A moldura de canto reto "colada" ao botão nos popups de barra de ferramentas (Tabela, Cor) é desenhada pelo
  VCL com `ShadowColor` (fundo ±64 de luminância, `updateSettings`): não é CSS.
- **Botões com conteúdo próprio no documento** (cabeçalho/rodapé, quebra de página, controle de conteúdo, desafixar tabela, menu de
  comentário): `weld::Button::set_custom_button` pinta o conteúdo como `* { background-image: url(png); border-radius: 0; border-width: 0 }`
  em prioridade APPLICATION (`WidgetBackground::use_custom_content` em `gtkinst.cxx`). Nosso CSS é USER: qualquer `background-image` nesses botões
  apaga o conteúdo e sobra uma pílula vazia. Por isso o reset dos gradientes do Adwaita fica numa única regra sem estado em `20-buttons.css` que
  exclui botões flat sem filho (sem `.text-button`/`.image-button`) e `button.small-button.popup.flat`. O GTK 3 não aceita `:not()` composto, nem
  `:empty`/`:has()`, e o caminho até eles (`fixed > scrolledwindow > viewport > grid`) não tem classe nem nome. Teste:
  `tests/gtk3_lo_custom_buttons.py` (botões reais dos `.ui` + provedor igual ao do LO; e botões comuns sem gradiente do Adwaita).
- **Teste:** `tests/gtk3_vcl_contexts.py` reconstrói todos os contextos (paridade com o fonte), acusa vazamentos do Adwaita em todos os
  estados e deriva as `StyleSettings`; `LibreOfficeVclContextTests` cobre 4 temas (claros e escuros) e exige `HelpColor` opaco e contrastes ≥ 4,5.
