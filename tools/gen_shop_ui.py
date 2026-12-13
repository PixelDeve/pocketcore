#!/usr/bin/env python3
"""Generates the BedWars custom shop screen (ui/bedwars_shop.json) from the shop catalogue.

Usage:  python3 gen_shop_ui.py <shop.toml | shop.rs> <out bedwars_shop.json>

How the screen works
  * One tab per category (the game's own `tab` control, like the creative inventory). Selecting a
    tab shows that category's page; the other pages are hidden by the engine.
  * Every page is a clipped window onto the SAME grid of container slots (the server sends the
    shop as one flat page). The page shifts the grid so its own rows sit at the top of the window.
  * Tiles are square. The item picture and amount come from the real slot; name, price and BUY
    are static text generated here. Tapping a tile sends the normal slot click, which the server
    turns into a purchase.

Layout contract with the server (src/bedwars/gui.rs `flat_slot`):
  4 columns; every category starts on a fresh row;
  slot of the k-th item of a category = (rows_before + k // 4) * 4 + k % 4.
"""
import json, re, sys

COLS = 4
PANEL_W, PANEL_H = 352, 168
TAB_X, TAB_Y, TAB_W, TAB_GAP = 6, 26, 64, 4
WIN_X, WIN_Y, WIN_MAX_H = 76, 26, 134
ACCENTS = [(0.35, 0.80, 0.40), (0.90, 0.32, 0.32), (0.35, 0.55, 0.95), (0.95, 0.80, 0.30), (0.75, 0.45, 0.95), (0.30, 0.80, 0.85)]
CUR = {  # currency -> (icon file, text colour)
    "iron": ("gui/newgui/bw_cur_iron.png", (0.85, 0.85, 0.90)),
    "gold": ("gui/newgui/bw_cur_gold.png", (1.00, 0.85, 0.25)),
    "emerald": ("gui/newgui/bw_cur_emerald.png", (0.35, 0.95, 0.45)),
}
CHAR_W = 4.8   # width of the default font per character, in UI units (measured on a phone)

def parse_catalog(path):
    text = open(path, encoding="utf-8").read()
    m = re.search(r'const DEFAULT_SHOP: &str = r#"(.*?)"#;', text, re.S)
    if m:
        text = m.group(1)
    cats, cur, item = [], None, None
    for raw in text.split("\n"):
        l = raw.strip()
        if not l or l.startswith("#"):
            continue
        if l == "[[category]]":
            cur = {"items": []}; cats.append(cur); item = None; continue
        if l == "[[category.item]]":
            item = {}; cur["items"].append(item); continue
        if "=" in l:
            k, v = [x.strip() for x in l.split("=", 1)]
            v = v.split("#")[0].strip().strip('"')
            (item if item is not None else (cur if cur is not None else {}))[k] = v
    return apply_loader_rules(cats)

def apply_loader_rules(cats):
    """Mirror Shop::load_or_create: a shop.toml without TNT (id 46) / Slime Block (id 165) gets them
    appended to the end of the file, i.e. to the last category."""
    has = lambda i: any(it.get("id") == str(i) for c in cats for it in c["items"])
    if cats and not has(46):
        cats[-1]["items"].append({"name": "TNT", "id": "46", "amount": "1", "currency": "gold", "price": "5"})
    if cats and not has(165):
        cats[-1]["items"].append({"name": "Slime Block", "id": "165", "amount": "1", "currency": "emerald", "price": "2"})
    return cats

def rows_of(cat):
    return (len(cat["items"]) + COLS - 1) // COLS

def flat_slot(cats, c, k):
    rows_before = sum(rows_of(x) for x in cats[:c])
    return (rows_before + k // COLS) * COLS + k % COLS

def img(name, tex, x, y, w, h, color=None, layer=3, alpha=None):
    d = {"type": "image", "texture": tex, "anchor_from": "top_left", "anchor_to": "top_left",
         "offset": [x, y], "size": [w, h], "layer": layer}
    if color:
        d["color"] = list(color) + [1.0]
    if alpha is not None:
        d["alpha"] = alpha
    return {name: d}

def lbl(name, text, x, y, color, layer=6, size=(60, 9), align="top_left", fit=None):
    """A label. A label without a size fills its parent and centres its text, so size + alignment
    are always set. `fit` = available width: use the small font only if the normal one would not fit."""
    d = {"type": "label", "text": text, "shadow": True, "alignment": align, "size": list(size),
         "anchor_from": "top_left", "anchor_to": "top_left", "offset": [x, y],
         "color": list(color) + [1.0], "layer": layer}
    if fit is not None and len(text) * CHAR_W > fit:
        d["font_size"] = "small"
    return {name: d}

def build(cats):
    n_tabs = len(cats)
    rows_total = sum(rows_of(c) for c in cats)
    max_rows = max(rows_of(c) for c in cats)
    P = min(67, WIN_MAX_H // max_rows)          # tile pitch (square tiles)
    T = P - 2                                   # tile size
    sc = T / 65.0
    ICON = max(16, round(28 * sc))
    ICON_TOP = round(4 * sc)
    NAME_Y, PRICE_Y = round(34 * sc), round(43 * sc)
    BUY_H = max(8, round(9 * sc))
    tab_h = min(30, (WIN_MAX_H - (n_tabs - 1) * TAB_GAP) // n_tabs)
    if T < 50:
        print(f"warning: a category has {max_rows} rows, tiles are only {T}x{T}", file=sys.stderr)
    WIN_W = COLS * P

    doc = {"namespace": "bw_shop"}
    # ---- the slot button: same clicks as the stock one, but no hover/tooltip child ----
    doc["bw_slot_button"] = {
        "type": "button", "focus_enabled": True, "default_focus_precedence": 1, "layer": 1,
        "bindings": [{"binding_type": "collection_details", "binding_condition": "visible",
                      "binding_collection_name": "$item_collection_name"}],
        "button_mappings": [
            {"from_button_id": "button.menu_select", "to_button_id": "button.container_take_all_place_all", "mapping_type": "pressed"},
            {"from_button_id": "button.menu_ok", "to_button_id": "button.container_take_all_place_all", "mapping_type": "pressed"},
            {"to_button_id": "button.container_slot_hovered", "mapping_type": "pressed"},
        ]}
    # ---- one grid cell: the real slot's picture + amount, and the tap target ----
    doc["shop_cell"] = {
        "type": "grid_item", "size": [P, P], "layer": 6,
        "$item_collection_name": "container_items",
        "controls": [
            {"icon_box": {"type": "panel", "size": [ICON, ICON], "anchor_from": "top_left", "anchor_to": "top_left",
                          "offset": [1 + (T - ICON) // 2, 1 + ICON_TOP], "layer": 8, "controls": [
                {"item": {"type": "label", "size": [ICON, ICON], "controls": [
                    {"@common.stack_count_label": {"offset": [0, 0]}},
                    {"@common.item_renderer": {"size": [ICON, ICON]}}]}}]}},
            {"slot_button@bw_shop.bw_slot_button": {"layer": 14, "size": ["100%", "100%"]}},
        ]}
    # ---- one grid copy per category, shifted so the category's rows start at the top ----
    row_start = 0
    pages = []
    for c, cat in enumerate(cats):
        rows = rows_of(cat)
        doc[f"bw_grid_{c}"] = {
            "type": "grid", "size": [WIN_W, rows_total * P],
            "anchor_from": "top_left", "anchor_to": "top_left", "offset": [0, -row_start * P], "layer": 7,
            "grid_dimensions": [COLS, rows_total], "collection_name": "container_items",
            "grid_item_template": "bw_shop.shop_cell"}
        accent = ACCENTS[c % len(ACCENTS)]
        tiles = []
        for k, it in enumerate(cat["items"]):
            col, lrow = k % COLS, k // COLS
            x0, y0 = col * P + 1, lrow * P + 1
            amount = int(it.get("amount", "1"))
            name = it["name"] + (f" x{amount}" if amount > 1 else "")
            icon, ccol = CUR.get(it["currency"].lower(), CUR["iron"])
            price = f"{it['price']} {it['currency'].capitalize()}"
            small_price = len(price) * CHAR_W > T - 12
            tw = len(price) * (CHAR_W / 2 if small_price else CHAR_W)
            px = x0 + max(2, int((T - (9 + 2 + tw)) / 2))
            buy_y = y0 + T - BUY_H - 1
            tiles += [
                img(f"t{k}_bg", "gui/newgui/newTouchScrollBox.png", x0, y0, T, T, (0.10, 0.12, 0.20), 3),
                img(f"t{k}_acc", "gui/newgui/newTouchScrollBox.png", x0, y0, T, 2, accent, 4),
                lbl(f"t{k}_name", name, x0, y0 + NAME_Y, (1, 1, 1), size=(T, 9), align="center", fit=T - 3),
                img(f"t{k}_cur", icon, px, y0 + PRICE_Y, 9, 9, None, 5),
                lbl(f"t{k}_price", price, px + 11, y0 + PRICE_Y, ccol, size=(int(tw) + 6, 9), fit=T - 12),
                img(f"t{k}_buy", "gui/newgui/newTouchScrollBox.png", x0 + 4, buy_y, T - 8, BUY_H, (0.18, 0.62, 0.30), 4),
                lbl(f"t{k}_buytxt", "BUY", x0 + 4, buy_y, (1, 1, 1), size=(T - 8, BUY_H), align="center"),
            ]
        win = {"type": "panel", "clips_children": True, "size": [WIN_W, rows * P],
               "anchor_from": "top_left", "anchor_to": "top_left", "offset": [WIN_X, WIN_Y], "layer": 4,
               "controls": [
                   {"static": {"type": "panel", "size": ["100%", "100%"], "layer": 3, "controls": tiles}},
                   {f"grid_{c}@bw_shop.bw_grid_{c}": {}}]}
        ty = TAB_Y + c * (tab_h + TAB_GAP)
        pages.append({f"bw_page_{c}": {
            "type": "panel", "visible": c == 0, "layer": 4, "size": ["100%", "100%"],
            "controls": [
                img("tab_on", "gui/newgui/newTouchScrollBox.png", TAB_X, ty, TAB_W, tab_h, tuple(a * 0.85 for a in accent), 10),
                img("tab_on_edge", "gui/newgui/newTouchScrollBox.png", TAB_X, ty, 3, tab_h, (1, 1, 1), 11),
                lbl("tab_on_txt", cat["name"], TAB_X + 8, ty + (tab_h - 8) // 2, (1, 1, 1), 12, size=(TAB_W - 10, 9), fit=TAB_W - 12),
                {"win": win}]}})
        row_start += rows

    # ---- inactive tab looks + invisible tab hit areas ----
    tab_visuals, tab_hits = [], []
    for c, cat in enumerate(cats):
        ty = TAB_Y + c * (tab_h + TAB_GAP)
        accent = ACCENTS[c % len(ACCENTS)]
        tab_visuals += [
            img(f"tab{c}_bg", "gui/newgui/newTouchScrollBox.png", TAB_X, ty, TAB_W, tab_h, (0.13, 0.15, 0.24), 4),
            img(f"tab{c}_acc", "gui/newgui/newTouchScrollBox.png", TAB_X, ty, 3, tab_h, accent, 5),
            lbl(f"tab{c}_txt", cat["name"], TAB_X + 8, ty + (tab_h - 8) // 2, (0.75, 0.78, 0.86), 6, size=(TAB_W - 10, 9), fit=TAB_W - 12),
        ]
        tab_hits.append({f"tab_{c}@common.tab": {
            "layer": 20, "anchor_from": "top_left", "anchor_to": "top_left", "offset": [TAB_X, ty], "size": [TAB_W, tab_h],
            "tab_group": 7, "tab_index": c + 1, "tab_content": f"bw_page_{c}"}})

    doc["shop_screen_main@common.inventory_screen_common"] = {
        "controls": [
            {"@common.container_gamepad_helpers": {}},
            {"@common.screen_background": {}},
            {"bw_root": {"type": "panel", "layer": 1, "size": [PANEL_W, PANEL_H],
                         "anchor_from": "center", "anchor_to": "center", "controls": [
                {"@common.input_panel": {}},
                img("frame", "gui/newgui/newTouchScrollBox.png", 0, 0, PANEL_W, PANEL_H, (1.0, 0.78, 0.2), 1),
                img("fill", "gui/newgui/Black.png", 2, 2, PANEL_W - 4, PANEL_H - 4, None, 2),
                lbl("title", "ITEM SHOP", 8, 6, (1.0, 0.85, 0.2), 6, size=(100, 12)),
                lbl("hint", "Pick a category, tap an item to buy it", 96, 9, (0.7, 0.72, 0.8), 6, size=(200, 9), fit=150),
                img("close_bg", "gui/newgui/newTouchScrollBox.png", PANEL_W - 18, 3, 15, 15, (0.75, 0.20, 0.20), 13),
                {"@common.close_button": {"offset": [-3, 3], "layer": 14}},
                {"tab_visuals": {"type": "panel", "size": ["100%", "100%"], "layer": 3, "controls": tab_visuals}},
                {"tabs": {"type": "panel", "size": ["100%", "100%"], "layer": 3, "controls": tab_hits}},
                *pages,
            ]}},
        ]}
    return doc, rows_total, P, T

def main():
    src, dst = sys.argv[1], sys.argv[2]
    cats = parse_catalog(src)
    doc, rows_total, P, T = build(cats)
    n_items = sum(len(c["items"]) for c in cats)
    with open(dst, "w", encoding="utf-8", newline="") as f:
        f.write("/* BedWars custom shop screen - generated by gen_shop_ui.py from the shop catalogue. */\n")
        json.dump(doc, f, indent=2)
        f.write("\n")
    print(f"generated {len(cats)} category tabs, {n_items} items, {rows_total} grid rows, {T}x{T} square tiles -> {dst}")

if __name__ == "__main__":
    main()
