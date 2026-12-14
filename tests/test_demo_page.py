"""演示网页生成器：数据必须来自真实运行，页面必须自包含。"""

from scripts.build_demo_page import collect, render


def test_demo_page_is_self_contained_and_uses_real_numbers() -> None:
    data = collect()
    html = render(data)

    # 自包含：不引用外部资源
    assert "<script src=" not in html
    assert "<link " not in html
    assert "http" not in html.split("<body")[0].replace("http-equiv", "")

    # 真实数据：31 条规则全 PASS，注入缺陷后 P18 FAIL
    assert len(data["good_results"]) == 31
    assert all(result.status.value == "PASS" for result in data["good_results"])
    fail = data["fail"]
    assert fail is not None and fail.rule_id == "P18"
    assert data["impact"]["summary"]["new_failures"] == 1

    # 页面上确实展示了这些数字
    assert "P18" in html
    assert "0.076 mm" in html
    assert "NET_OUT · 3 mil" in html
    assert html.count('class="slide"') == 8


def test_demo_page_never_claims_auto_routing() -> None:
    html = render(collect())
    assert "不自动布线" in html
    assert "不自动布局" in html
