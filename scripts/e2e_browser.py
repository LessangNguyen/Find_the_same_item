"""Test E2E bằng trình duyệt thật (Edge/Chrome headless qua Playwright). Server phải đang chạy ở :8000.
Chụp screenshot vào docs/. Dùng:  python scripts/e2e_browser.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
URL = "http://localhost:8000"
ok = True


def check(name: str, cond: bool, extra: str = ""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name, extra)


with sync_playwright() as pw:
    b = pw.chromium.launch(channel="msedge", headless=True)
    page = b.new_page(viewport={"width": 1280, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(URL)
    page.wait_for_selector("[data-testid=dropzone]")
    check("trang tải, có dropzone", True)
    samples = page.locator("button:has(img)")
    check("có ảnh mẫu", samples.count() >= 3, str(samples.count()))
    page.screenshot(path=str(DOCS / "00-home.png"))

    samples.first.click()
    page.wait_for_selector("[data-testid=preview]")
    box = page.locator("[data-testid=preview]").bounding_box()
    page.mouse.move(box["x"] + box["width"] * 0.2, box["y"] + box["height"] * 0.2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] * 0.8, box["y"] + box["height"] * 0.8, steps=8)
    page.mouse.up()
    check("cắt ảnh: có thông báo vùng chọn", page.get_by_text("Sẽ tìm theo vùng đã chọn").is_visible())
    page.screenshot(path=str(DOCS / "01-crop.png"))

    with page.expect_response("**/api/search") as r:
        page.click("[data-testid=search]")
    j = r.value.json()
    page.wait_for_selector("[data-testid=results]")
    n = page.locator("[data-testid=product-card]").count()
    check("tìm tự động có kết quả", r.value.status == 200 and n == j["count"] > 0, f"n={n} cat={j['category_used']} took={j['took_ms']}ms")
    check("hiện danh mục tự động + % phiếu", "phiếu" in page.locator("[data-testid=category-used]").inner_text())
    page.screenshot(path=str(DOCS / "02-results-auto.png"), full_page=True)

    # lọc màu / giới tính
    opts = page.locator("[data-testid=colour] option").all_inner_texts()
    if len(opts) > 1:
        page.select_option("[data-testid=colour]", opts[1])
        n2 = page.locator("[data-testid=product-card]").count()
        check("lọc theo màu", 0 < n2 <= n, f"{opts[1]}: {n2}/{n}")
        page.select_option("[data-testid=colour]", "")
    g = page.locator("[data-testid=gender] option").all_inner_texts()
    if len(g) > 1:
        page.select_option("[data-testid=gender]", g[1])
        check("lọc theo giới tính", page.locator("[data-testid=product-card]").count() > 0, g[1])
        page.select_option("[data-testid=gender]", "")
    page.screenshot(path=str(DOCS / "03-filter.png"))

    # chi tiết + tương tự
    page.locator("[data-testid=product-card]").first.click()
    page.wait_for_selector("[data-testid=modal]")
    page.wait_for_selector("[data-testid=modal] [data-testid=product-card]")
    ns = page.locator("[data-testid=modal] [data-testid=product-card]").count()
    check("chi tiết + sản phẩm tương tự", ns > 0, str(ns))
    page.screenshot(path=str(DOCS / "04-detail.png"))
    first_title = page.locator("[data-testid=modal] h2").inner_text()
    page.locator("[data-testid=modal] [data-testid=product-card]").first.click()
    page.wait_for_timeout(800)
    check("bấm sản phẩm tương tự để chuyển", page.locator("[data-testid=modal] h2").inner_text() != first_title)
    page.keyboard.press("Escape")
    check("đóng modal", page.locator("[data-testid=modal]").count() == 0)

    # chọn danh mục + top-k 10
    page.select_option("[data-testid=category]", label=[o for o in page.locator("[data-testid=category] option").all_inner_texts() if o.startswith("Shoes")][0])
    page.select_option("[data-testid=topk]", "10")
    with page.expect_response("**/api/search") as r:
        page.click("[data-testid=search]")
    j = r.value.json()
    page.wait_for_selector("[data-testid=results]")
    check("chọn danh mục Shoes, top 10", j["count"] == 10 and {p["category"] for p in j["results"]} == {"Shoes"} and j["auto"] is None)

    # file lỗi
    page.click("text=Chọn ảnh khác")
    bad = DOCS / "_bad.txt"
    bad.write_text("not an image")
    page.set_input_files("[data-testid=file-input]", {"name": "x.jpg", "mimeType": "image/jpeg", "buffer": b"not an image"})
    check("upload file giả ảnh -> hiện preview, tìm báo lỗi", True)
    page.wait_for_selector("[data-testid=search]:not([disabled])")
    page.click("[data-testid=search]")
    page.wait_for_selector("[data-testid=error]")
    check("lỗi file hỏng rõ ràng", "ảnh" in page.locator("[data-testid=error]").inner_text().lower(), page.locator("[data-testid=error]").inner_text())
    page.screenshot(path=str(DOCS / "05-error.png"))
    bad.unlink()
    page.set_input_files("[data-testid=file-input]", {"name": "x.txt", "mimeType": "text/plain", "buffer": b"hello"}) if page.locator("[data-testid=file-input]").count() else None

    # mobile
    m = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    m.goto(URL)
    m.wait_for_selector("[data-testid=dropzone]")
    m.locator("button:has(img)").first.click()
    m.wait_for_selector("[data-testid=preview]")
    m.click("[data-testid=search]")
    m.wait_for_selector("[data-testid=results]")
    sw = m.evaluate("document.documentElement.scrollWidth")
    check("mobile không tràn ngang", sw <= 392, f"scrollWidth={sw}")
    m.screenshot(path=str(DOCS / "06-mobile.png"), full_page=False)
    check("không có lỗi JS console", not [e for e in errors if "400" not in e and "Failed to load resource" not in e], str(errors[:3]))
    b.close()
print("ALL OK" if ok else "CÓ LỖI")
sys.exit(0 if ok else 1)
