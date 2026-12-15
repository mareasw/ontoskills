from benchmark.skills.study import line_coverage


def test_line_coverage_full():
    markdown = "# Title\n\nParagraph text.\n\n```python\nx = 1\n```\n"
    assert line_coverage(markdown) == 100.0


def test_line_coverage_empty():
    assert line_coverage("") == 100.0
