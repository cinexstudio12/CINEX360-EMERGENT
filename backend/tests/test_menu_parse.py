"""Menu suggestions stay unconfirmed until a separate save."""

from app.services.menu_parse import parse_menu_text, suggest_menu


def test_text_menu_is_a_suggestion():
    text = "Masala Dosa, 120\nFilter Coffee - 80\nnot a dish line\n"
    items = parse_menu_text(text)
    assert items == [
        {"name": "Masala Dosa", "price": "120.00"},
        {"name": "Filter Coffee", "price": "80.00"},
    ]


def test_csv_menu_uses_the_header():
    text = "item,price\nChicken Rice,8.50\n"
    assert parse_menu_text(text) == [{"name": "Chicken Rice", "price": "8.50"}]


def test_a_photo_is_a_stub_and_not_invented_items():
    result = suggest_menu("menu.jpg", b"\xff\xd8\xff not really parsed")
    assert result["parser"] == "stub"
    assert result["items"] == []
    assert "confirm" in result["note"].lower()
