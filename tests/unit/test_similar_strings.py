"""
find_similar_strings must not end the program: with no affiliations it called sys.exit(),
which cut the processing summary short and exited with code 0.

Run with:
    pytest tests/unit/test_similar_strings.py -v
"""

import pytest

from scraplog.utils.string_comparators import find_similar_strings


@pytest.mark.parametrize("strings", [set(), {"nokia"}, {"nokia", "intel"}])
def test_no_similar_strings_is_an_empty_set(strings):
    assert find_similar_strings(strings) == set()


def test_similar_pair_is_found():
    ((first, second, ratio),) = find_similar_strings({"ericsson", "ericson", "intel"})
    assert {first, second} == {"ericsson", "ericson"} and ratio >= 0.8
