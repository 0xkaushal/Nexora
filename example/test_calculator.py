"""
Tests for the calculator module.
"""
import pytest
from calculator import add, subtract, multiply, divide, average, factorial


def test_add():
    assert add(2, 3) == 5
    assert add(-1, 1) == 0
    assert add(0, 0) == 0


def test_subtract():
    assert subtract(5, 3) == 2
    assert subtract(0, 5) == -5


def test_multiply():
    assert multiply(3, 4) == 12
    assert multiply(-2, 5) == -10
    assert multiply(0, 100) == 0


def test_divide_normal():
    assert divide(10, 2) == 5.0
    assert divide(9, 3) == 3.0


def test_divide_by_zero():
    # Should raise ValueError, but currently raises ZeroDivisionError
    with pytest.raises(ValueError, match="Cannot divide by zero"):
        divide(10, 0)


def test_average_normal():
    assert average([1, 2, 3, 4, 5]) == 3.0
    assert average([10, 20]) == 15.0


def test_average_empty_list():
    # Should raise ValueError, but currently raises ZeroDivisionError
    with pytest.raises(ValueError, match="Cannot average an empty list"):
        average([])


def test_factorial_normal():
    assert factorial(0) == 1
    assert factorial(1) == 1
    assert factorial(5) == 120


def test_factorial_negative():
    # Should raise ValueError, but currently recurses infinitely / crashes
    with pytest.raises(ValueError, match="Factorial is not defined for negative numbers"):
        factorial(-1)
