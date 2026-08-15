"""
A simple calculator module.
"""


def add(a: float, b: float) -> float:
    return a + b


def subtract(a: float, b: float) -> float:
    return a - b


def multiply(a: float, b: float) -> float:
    return a * b


def divide(a: float, b: float) -> float:
    # BUG: no check for division by zero
    return a / b


def average(numbers: list) -> float:
    # BUG: does not handle empty list
    return sum(numbers) / len(numbers)


def factorial(n: int) -> int:
    # BUG: does not handle negative numbers
    if n == 0:
        return 1
    return n * factorial(n - 1)
