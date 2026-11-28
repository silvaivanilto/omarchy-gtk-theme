# Agente: libreoffice-gtk3

Especialista em **como o LibreOffice (plugin VCL `gtk3`) é desenhado** e em como manter o tema gerado por
`bin/omarchy-gtk-apply` (`~/.config/gtk-3.0/omarchy.css`) correto nele.
Complementa [omarchy-gtk-theme.md](omarchy-gtk-theme.md) (regras gerais de GTK 3/4 do projeto).

> Origem dos fatos: **[local]** = observado nesta máquina (binários, env, CSS gerado);
> **[doc]** = documentação pública do LibreOffice/TDF e GTK; **[inferido]** = dedução, validar com o GTK Inspector.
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
- **[doc]** `SAL_USE_VCLPLUGIN` escolhe o plugin (`gen`, `gtk3`, `gtk4`, `kf6`, `qt6`…); também via `soffice -env:SAL_USE_VCLPLUGIN=…`.
  Confirmar o plugin ativo em _Ajuda > Sobre_ (linha "UI render" / "VCL: gtk3").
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
  **[inferido]** Esse bloco é para um widget auxiliar invisível; **não depender de `popover` para aparência dos menus do LO** e
  não achar que o tema "falhou" nesse widget.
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
python3 tests/test_apply_parity.py        # paridade + zero erros de parse GTK 3
gjs -m tests/test_theme.mjs
bin/omarchy-gtk-apply --install-hooks     # regra do usuário: sempre ao final
```

(`npm test` pode falhar por causa do shim do mise.)

## 7. Limites

- Não editar arquivos do LibreOffice em `/usr/lib/libreoffice` nem o perfil do usuário sem pedir.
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
- **`HighlightColor` / `HighlightTextColor` (Calc cabeçalhos ativos e seleções VCL):** **[local]** `GtkSalGraphics::updateSettings()` em `libvclplug_gtk3lo.so` consulta um `GtkWidgetPath` sintético (`gtk_widget_path_append_type(GTK_TYPE_TEXT_VIEW)` + classe `.view`, **sem** `object_name`, em `GTK_STATE_FLAG_SELECTED`) e descarta o canal alfa em `style_context_get_background_color()`. Se cair na regra genérica `.view:selected` (`accent_fill` + `accent`), vira `accent` opaco sobre `accent` opaco (texto invisível nos cabeçalhos de linha/coluna ativos do Calc). Por isso `libreoffice-gtk3.css` define `GtkTextView.view:selected, GtkTextView.view:focus:selected { background-color: {{accent}}; color: {{accent_fg}}; }` sem afetar `treeview.view:selected` nem `textview text selection`. O mesmo contexto em estado `NORMAL` define `FieldColor` (`field_bg`, pré-mistura opaca de `normal_fill` sobre `bg` para igualar a linha de entrada do Calc e o editor do Math ao `entry`) e em `INSENSITIVE` define `DarkShadowColor` (`dark_shadow`, suavizando as alças de `SplitWindow` no Math/Calc).
- **Linha de entrada do Calc (`inputbar.ui`) e classes internas do LO:** `omarchy-libreoffice.css` restaura no final do arquivo as regras embutidas do `libvclplug_gtk3lo.so` que `PRIORITY_USER` sobrescrevia (`button.small-button` incluindo `.flat`/`:disabled`, `toolbar.small-button`, `combobox.novertpad`, `notebook.overflow`), zera `min-height`/`min-width` do slider em `scrolledwindow#monoborder scrollbar` (evitando que o `GtkScrolledWindow` estoure a altura de linha única do `ScInputBarGroup` e corte a borda inferior) e estiliza `scrolledwindow#monoborder.frame` com `field_bg` + `b_normal`/`b_hover`/`b_focus` para alinhar ao combobox `A1` sem halo interno. Toolbars inline da Sidebar (`toolbar.small-button`, `scrolledwindow viewport toolbar`) ficam sem borda/padding, `button.image-button.popup:not(.small-button)` alinha o `⋮` do Start Center ao `cbFilter` sem quebrar `hfmenubutton.ui`, o popup `window#gtk-combobox-popup-window treeview.view` evita `:focus` (que tingia toda a lista), `box#combobox` usa `b_normal`/`b_hover`/`b_focus` completos (com `border-image: none` em `:disabled`), e ícones desabilitados em `toolbutton` recebem `opacity: 0.4`.
