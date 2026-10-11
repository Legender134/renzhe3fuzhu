"""Closed shop recognizers derived from pinned MIT MR3A and inspected local UI."""
import json
from copy import deepcopy


def shop_graphs(source):
    pipeline = source / "assets/resource/pipeline"
    shop = json.loads((pipeline / "每日商店.json").read_text("utf-8"))
    launch = json.loads((pipeline / "启动游戏.json").read_text("utf-8"))
    graph = {}

    def add(name, recognition, **extra):
        graph["玩法_" + name] = dict(
            recognition=recognition, action={"type": "DoNothing"},
            next=[], on_error=[], timeout=1000, pre_delay=0, post_delay=0,
            **extra)

    def ocr(name, roi, expected, **extra):
        add(name, {"type": "OCR", "param": {
            "roi": roi, "expected": [expected], "threshold": .8}}, **extra)

    def template(name, roi, path, threshold=.8):
        add(name, {"type": "TemplateMatch", "param": {
            "roi": roi, "template": [path], "green_mask": True,
            "threshold": threshold}})

    def color(name, roi, lower, upper, count):
        add(name, {"type": "ColorMatch", "param": {
            "roi": roi, "lower": [lower], "upper": [upper],
            "count": count, "connected": False}})

    def all_(name, *parts, box=0):
        add(name, {"type": "And", "param": {
            "all_of": ["玩法_" + part for part in parts], "box_index": box}})

    def target(name, roi, *proof):
        add(name + "_target", {"type": "DirectHit", "param": {"roi": roi}})
        all_(name, *proof, name + "_target", box=len(proof))

    add("shop_home", deepcopy(launch["启动游戏到了主页面"]["recognition"]))
    graph["玩法_shop_home"]["recognition"]["param"]["roi"] = [10, 400, 100, 90]
    add("shop_icon", deepcopy(shop["进入商店"]["recognition"]))
    all_("shop_enter", "shop_home", "shop_icon", box=1)
    # The artistic recommendation title fluctuates below OCR confidence on
    # Android. Prove this free navigation page by its fixed tab bar and back
    # glyph; actual purchase authority remains the separate exact D-book graph.
    template("shop_back_icon", [0, 0, 125, 100], "返回按钮.png")
    ocr("shop_value_text", [250, 660, 145, 60], r"^超值特惠$")
    ocr("shop_appearance_text", [475, 660, 145, 60], r"^外观商店$")
    ocr("shop_limited_text", [710, 660, 150, 60], r"^限购商店$")
    ocr("shop_mystery_text", [870, 630, 245, 90], r"^神秘商店$")
    all_("shop_page", "shop_back_icon", "shop_value_text", "shop_appearance_text",
         "shop_limited_text", "shop_mystery_text")
    target("shop_mystery_tab", [875, 630, 235, 85], "shop_page")
    add("shop_auto_refresh", deepcopy(shop["神秘商店页面"]["recognition"]))
    all_("shop_mystery_page", "shop_auto_refresh", "shop_mystery_text")
    all_("shop_back", "shop_mystery_page", "shop_back_icon", box=1)

    xs = (20, 258, 496, 733)
    for slot in range(8):
        x = xs[slot % 4]
        y = 112 if slot < 4 else 382
        ocr(f"shop_title_{slot}", [x, y, 225, 43], r"^D级悬赏奖册$")
        ocr(f"shop_remaining_{slot}", [x + 25, y + 36, 185, 45],
            r"^剩余次数[:：]?\s*1/1$")
        ocr(f"shop_soldout_count_{slot}", [x + 20, y + 34, 195, 55],
            r"^剩余次数[:：]?\s*0/1$")
        ocr(f"shop_pack_{slot}", [x + 105, y + 148, 80, 60], r"^[xX×]1$")
        template(f"shop_coin_{slot}", [x + 55, y + 185, 85, 60], "神秘商店忍币.png")
        ocr(f"shop_price_{slot}", [x + 90, y + 185, 125, 60], r"^(?:3000|2700)$")
        target(f"shop_card_{slot}", [x + 25, y + 85, 185, 150],
               "shop_mystery_page", f"shop_title_{slot}", f"shop_remaining_{slot}",
               f"shop_pack_{slot}", f"shop_coin_{slot}", f"shop_price_{slot}")
        all_(f"shop_soldout_{slot}", "shop_mystery_page",
             f"shop_title_{slot}", f"shop_soldout_count_{slot}")

    ocr("shop_availability_scan", [0, 100, 970, 360], r".+")
    # Keep the complete eight-card scan within the unchanged fresh-frame gate.
    graph["玩法_shop_availability_scan"]["recognition"]["param"]["model"] = "pve_navigation"
    for slot in range(8):
        add(f"shop_no_soldout_{slot}", {"type": "Custom", "param": {
            "custom_recognition": "ShopNoSoldout",
            "custom_recognition_param": {"slot": slot}}})
        all_(f"shop_open_{slot}", f"shop_card_{slot}",
             f"shop_no_soldout_{slot}")

    ocr("shop_dialog_title", [500, 45, 340, 85], r"^D级悬赏奖册$")
    ocr("shop_dialog_subtitle", [490, 95, 360, 55], r"^获得一个D级悬赏奖册$")
    ocr("shop_dialog_treasure", [500, 185, 390, 75], r"^随机D级宝物\s*[xX×]1$")
    ocr("shop_dialog_blood", [500, 320, 390, 85], r"^神龙之血\s*[xX×]15$")
    # The fixed D-book pack has a broad empty cream lower panel. A quantity
    # strip (minus / number / plus / MAX) replaces this entire region on
    # variable-quantity products, so absence is positively proven by layout.
    color("shop_dialog_single_pack", [450, 500, 400, 100],
          [170, 180, 180], [255, 255, 255], 35000)
    all_("shop_d_dialog", "shop_dialog_title", "shop_dialog_subtitle",
         "shop_dialog_treasure", "shop_dialog_blood", "shop_dialog_single_pack")
    template("shop_dialog_coin", [500, 620, 75, 80], "神秘商店忍币1.png")
    ocr("shop_dialog_price", [555, 620, 125, 80], r"^(?:3000|2700)$")
    ocr("shop_dialog_buy_text", [680, 620, 110, 80], r"^购买$")
    target("shop_purchase", [500, 620, 290, 80], "shop_d_dialog",
           "shop_dialog_coin", "shop_dialog_price", "shop_dialog_buy_text")

    ocr("shop_reward_title", [350, 65, 580, 160], r"^(?:获得奖励|恭喜获得)$")
    ocr("shop_reward_blood", [250, 180, 780, 380], r"^神龙之血$")
    ocr("shop_reward_blood_count", [250, 180, 780, 380], r"^[xX×]?15$")
    ocr("shop_reward_confirm", [500, 585, 280, 125], r"^确定$")
    all_("shop_reward", "shop_reward_title", "shop_reward_blood",
         "shop_reward_blood_count", "shop_reward_confirm")
    all_("shop_reward_close", "shop_reward", "shop_reward_confirm", box=1)

    graph["玩法_shopentry"] = dict(
        action={"type": "Custom", "param": {
            "custom_action": "ShopFlow",
            "custom_action_param": {
                "task": "shop", "sku": "shop_d_book", "currency": "coins",
                "price": 3000, "quantity": 1}}},
        next=[], on_error=[], max_hit=1)
    from shop_wind_graphs import shop_wind_graphs
    graph.update(shop_wind_graphs())
    return {"预算商店": graph}
