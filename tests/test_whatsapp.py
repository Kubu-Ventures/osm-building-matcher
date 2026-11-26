from osm_building_matcher.whatsapp import parse_chat

ANDROID = """20/11/2026, 19:57 - Messages and calls are end-to-end encrypted.
20/11/2026, 19:57 - Jane Doe: location: https://maps.google.com/?q=-0.7214,37.1605
20/11/2026, 19:58 - Jane Doe: Accurate to 8 m
20/11/2026, 19:58 - Jane Doe: Unity Butchery
next to the chemist
20/11/2026, 19:59 - Jane Doe: IMG-20261120-WA0011.jpg (file attached)
20/11/2026, 20:00 - John Roe: location: https://maps.google.com/?q=-0.7220,37.1610
20/11/2026, 20:01 - Jane Doe: this text belongs to nobody's point
"""

IOS = """[20/11/2026, 19:57:03] Jane Doe: ‎location: https://maps.google.com/?q=-0.7214,37.1605
[20/11/2026, 19:58:10] Jane Doe: accurate to 12m
[20/11/2026, 19:58:30] Jane Doe: ‎<attached: 00000011-PHOTO-2026-11-20.jpg>
"""


def test_android_export():
    feats = parse_chat(ANDROID)["features"]
    assert len(feats) == 2
    p1, p2 = (f["properties"] for f in feats)
    assert feats[0]["geometry"]["coordinates"] == [37.1605, -0.7214]
    assert p1["accuracy_m"] == 8.0
    assert "Unity Butchery\nnext to the chemist" in p1["message"]
    assert p1["photos"] == ["IMG-20261120-WA0011.jpg"]
    assert p2["accuracy_m"] is None
    assert p2["message"] == ""


def test_names_are_replaced_by_default():
    feats = parse_chat(ANDROID)["features"]
    assert [f["properties"]["username"] for f in feats] == ["reporter-1", "reporter-2"]
    kept = parse_chat(ANDROID, keep_names=True)["features"]
    assert kept[0]["properties"]["username"] == "Jane Doe"


def test_ios_export():
    feats = parse_chat(IOS)["features"]
    assert len(feats) == 1
    p = feats[0]["properties"]
    assert p["accuracy_m"] == 12.0
    assert p["photos"] == ["00000011-PHOTO-2026-11-20.jpg"]
