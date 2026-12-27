<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <title>GTK Showcase</title>
  <desc>A dark window of GTK controls: a switch in the main color, a slider with its knob in the highlight, and two buttons, each piece with a hard shadow.</desc>
  <defs>
    <linearGradient id="main" x1="0" y1="0" x2="1" y2="1">
      <stop stop-color="{{ icon_main }}"/>
      <stop offset="1" stop-color="{{ icon_main_end }}"/>
    </linearGradient>
  </defs>
  <g transform="translate(256 256) scale(1.2) translate(-256 -256)">
    <!-- The window; one hard shadow, as Foot's terminal. -->
    <rect x="84" y="84" width="344" height="344" rx="26" fill="{{ icon_shadow }}" transform="translate(0 8)"/>
    <rect x="84" y="84" width="344" height="344" rx="26" fill="{{ icon_body }}" stroke="{{ icon_edge }}" stroke-width="3"/>
    <!-- The switch, turned on. -->
    <rect x="124" y="124" width="264" height="112" rx="56" fill="{{ icon_shadow }}" transform="translate(0 8)"/>
    <rect x="124" y="124" width="264" height="112" rx="56" fill="url(#main)"/>
    <circle cx="332" cy="180" r="40" fill="{{ icon_shadow }}" opacity=".35" transform="translate(0 6)"/>
    <circle cx="332" cy="180" r="40" fill="{{ icon_paper }}"/>
    <!-- The slider. -->
    <rect x="124" y="286" width="264" height="16" rx="8" fill="{{ icon_ink }}" opacity=".55"/>
    <rect x="124" y="286" width="104" height="16" rx="8" fill="{{ icon_paper }}"/>
    <circle cx="228" cy="294" r="26" fill="{{ icon_shadow }}" transform="translate(0 7)"/>
    <circle cx="228" cy="294" r="26" fill="{{ icon_mark }}"/>
    <!-- The buttons. -->
    <rect x="124" y="350" width="124" height="40" rx="12" fill="{{ icon_ink }}"/>
    <rect x="264" y="350" width="124" height="40" rx="12" fill="{{ icon_shadow }}" transform="translate(0 6)"/>
    <rect x="264" y="350" width="124" height="40" rx="12" fill="url(#main)"/>
  </g>
</svg>
