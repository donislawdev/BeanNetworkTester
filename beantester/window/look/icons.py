"""Icons as drawing instructions, so one icon follows every theme colour, size and screen scale.
A 24x24 box; the colour is filled in when it is drawn. (Outlines in the manner of Feather, MIT.)"""
STROKE = {
    "sliders": '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.6"/><circle cx="8" cy="17" r="2.6"/>',
    "pulse": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "chart": '<path d="M4 4v14.500a1.500 1.500 0 0 0 1.500 1.500H20"/><path d="m8 14.500 3.500-4.500 3 2.500L19.500 6"/>',
    "report": '<rect x="5" y="4.500" width="14" height="16.500" rx="2"/><path d="M9.500 3h5v3h-5zM9 11h6M9 15.500h4"/>',
    "left": '<path d="m15 6-6 6 6 6"/>',
    "nodes": '<circle cx="12" cy="5" r="2.6"/><circle cx="5" cy="19" r="2.6"/><circle cx="19" cy="19" r="2.6"/><path d="M12 7.6V12M12 12l-5.3 4.8M12 12l5.3 4.8"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/>',
    "tool": '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-8 8l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 8-8z"/>',
    "gear": '<circle cx="12" cy="12" r="3"/><path d="M12 2.500v3M12 18.500v3M2.500 12h3M18.500 12h3M5.300 5.300l2.100 2.100M16.600 16.600l2.100 2.100M5.300 18.700l2.100-2.100M16.600 7.400l2.100-2.100"/><circle cx="12" cy="12" r="6.500"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    "alert": '<path d="M10.300 3.900 1.800 18a2 2 0 0 0 1.700 3h17a2 2 0 0 0 1.700-3L13.700 3.900a2 2 0 0 0-3.400 0zM12 9v4M12 17h.01"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "box": '<rect x="3" y="3" width="18" height="18" rx="4"/>',
    "box_on": '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="m7.500 12.500 3 3 6-6.500"/>',
    "cross": '<path d="M6 6l12 12M18 6 6 18"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20.500 20.500-4.500-4.500"/>',
    "back": '<path d="M8.500 5 4 9.500 8.500 14"/><path d="M4 9.500h10.500a5 5 0 0 1 0 10H10"/>',
    "down": '<path d="m6 9 6 6 6-6"/>',
    "right": '<path d="m9 6 6 6-6 6"/>',
    "fold": '<path d="m11 6-6 6 6 6M18 6l-6 6 6 6"/>',
    "unfold": '<path d="m13 6 6 6-6 6M6 6l6 6-6 6"/>',
    "up": '<path d="m6 15 6-6 6 6"/>',
    "arrow_down": '<path d="M12 4v15M6 13l6 6 6-6"/>',
    "arrow_up": '<path d="M12 20V5M6 11l6-6 6 6"/>',
    "wifi": '<path d="M5 12.600a10 10 0 0 1 14 0M1.800 9a15 15 0 0 1 20.400 0M8.500 16.100a5 5 0 0 1 7 0M12 20h.01"/>',
    "bars": '<path d="M4 20v-4M9.300 20v-8M14.700 20V8M20 20V4"/>',
    "window": '<rect x="3" y="4" width="18" height="16" rx="2.500"/><path d="M3 9h18M6.500 6.500h.01M9.500 6.500h.01"/>',
    "folder": '<path d="M3 6.500a2 2 0 0 1 2-2h4.500l2 2.500H19a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "home": '<path d="m3 10 9-7 9 7v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM9 21v-8h6v8"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18"/>',
    "satellite": '<path d="M4 13a7 7 0 0 0 7 7M4 9a11 11 0 0 1 11 11"/><path d="m9 15 4.500-4.500M13 6.500l4.500 4.500 3-3L16 3.500z"/>',
    "plane": '<path d="M21.500 2.500 11 13M21.500 2.500l-7 19-3.500-8.500L2.500 9.500z"/>',
    "train": '<rect x="5" y="3" width="14" height="14" rx="3"/><path d="M5 11h14M9 14h.01M15 14h.01M8 17l-2 4M16 17l2 4"/>',
    "phone": '<rect x="7" y="2.500" width="10" height="19" rx="2.500"/><path d="M11 18h2"/>',
    "cable": '<path d="M7 3v5M11 3v5M5 8h8v3a4 4 0 0 1-8 0zM9 15v2a4 4 0 0 0 8 0v-6a3 3 0 0 1 3-3"/>',
    "cup": '<path d="M4 9h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM17 10h1.500a2.500 2.500 0 0 1 0 5H17M8 3v2.500M12.500 3v2.500"/>',
    "queue": '<path d="M4 6h16M4 12h10M4 18h5"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "shield": '<path d="M12 3 4.500 6v5.500c0 4.500 3.200 8 7.500 9.500 4.300-1.500 7.500-5 7.500-9.500V6z"/>',
    "bug": '<path d="M8.500 8a3.500 3.500 0 0 1 7 0"/><rect x="7" y="8" width="10" height="12.500" rx="5"/>'
           '<path d="M12 12v8.500M7 11.500 4 9.500M17 11.500l3-2M7 15H3M17 15h4M8 18.500 5 21M16 18.500l3 2.500M9.500 5 8 3M14.500 5 16 3"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.500"/><path d="M12 12h.01"/>',
    "file": '<path d="M14 3H6.500A1.500 1.500 0 0 0 5 4.500v15A1.500 1.500 0 0 0 6.500 21h11a1.500 1.500 0 0 0 1.500-1.500V8zM14 3v5h5"/>',
    "save": '<path d="M12 3.500v11M7.500 10l4.500 4.500 4.500-4.500"/><path d="M4 15v3.500A1.500 1.500 0 0 0 5.500 20h13a1.500 1.500 0 0 0 1.500-1.500V15"/>',
    "open": '<path d="M3 18.500v-13A1.500 1.500 0 0 1 4.500 4H9l2.500 2.500h7A1.500 1.500 0 0 1 20 8v2"/><path d="m3 18.500 2.700-7.500a1.500 1.500 0 0 1 1.400-1H21l-2.800 8.500a1.500 1.500 0 0 1-1.400 1H4.200A1.200 1.200 0 0 1 3 18.500z"/>',
    "copy": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4.500A1.500 1.500 0 0 1 3 13.500v-9A1.500 1.500 0 0 1 4.500 3h9A1.500 1.500 0 0 1 15 4.500V5"/>',
    "columns": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/>',
    "pause": '<path d="M8 5v14M16 5v14"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "monitor": '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    "scan": '<path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2M4 12h16"/>',
    "compare": '<path d="M7 20V9M7 9l-3.500 3.500M7 9l3.500 3.500M17 4v11M17 15l-3.500-3.500M17 15l3.500-3.500"/>',
    "heart": '<path d="M12 20.500 4 12.700a5 5 0 0 1 7-7.100l1 1 1-1a5 5 0 0 1 7 7.100z"/>',
    "code": '<path d="m8 7-5 5 5 5M16 7l5 5-5 5"/>',
    "bookmark": '<path d="M6.500 3.500h11v17L12 16.500l-5.500 4z"/>',
    "star": '<path d="m12 3.500 2.600 5.400 5.900.800-4.300 4.100 1 5.900-5.200-2.800-5.200 2.800 1-5.900L3.500 9.700l5.900-.800z"/>',
    "trash": '<path d="M4 6.500h16M9 6.500V4h6v2.500M6 6.500l1 14h10l1-14M10 10.500v6M14 10.500v6"/>',
    "cut": '<path d="M9.500 8H7a4 4 0 0 0 0 8h2.500M14.500 8H17a4 4 0 0 1 0 8h-2.500M10.500 5l-1-2M13.500 19l1 2"/>',
    "pen": '<path d="M4 20l1-4.500L16.500 4a2 2 0 0 1 2.800 0l.7.700a2 2 0 0 1 0 2.800L8.500 19z"/>',
    "door": '<rect x="6" y="3" width="12" height="18" rx="1.500"/><path d="M14.500 12h.01M3 21h18"/>',
    "devices": '<rect x="2.500" y="5" width="13" height="10" rx="1.500"/><rect x="17" y="9" width="4.500" height="10" rx="1.200"/><path d="M6 19h7"/>',
    "question": '<circle cx="12" cy="12" r="9"/><path d="M9.500 9.300a2.600 2.600 0 0 1 5 .700c0 1.700-2.500 2.200-2.500 3.700M12 17h.01"/>',
}
FILL = {
    "play": '<path d="M7 4.800v14.400c0 .8.900 1.300 1.600.8l11-7.200c.6-.4.600-1.300 0-1.600l-11-7.200c-.7-.5-1.600 0-1.600.8z"/>',
    "stop": '<rect x="5.500" y="5.500" width="13" height="13" rx="2.500"/>',
    "more": '<circle cx="5.500" cy="12" r="1.900"/><circle cx="12" cy="12" r="1.900"/><circle cx="18.500" cy="12" r="1.900"/>',
    "dot": '<circle cx="12" cy="12" r="5"/>',
    "star_on": '<path d="m12 2.500 2.900 6 6.600.900-4.800 4.600 1.200 6.500-5.900-3.100-5.900 3.100 1.200-6.500L2.500 9.400l6.600-.900z"/>',
}


def svg(name, color):
    if name in FILL:
        body, style = FILL[name], f'fill="{color}"'
    else:
        body = STROKE[name]
        style = (f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" '
                 'stroke-linejoin="round"')
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g {style}>{body}</g></svg>'
