"""The real tools: plain Python, no AI. The agent calls these instead of guessing."""
from word2number import w2n

# word2number only reads words, so "3 million" becomes "three million" first
DIGIT_TO_WORD = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
}


NEGATIVE_WORDS = {"negative", "minus"}


def text_to_number(text: str) -> int:
    """Turn '42', 'thirty million', '3 million' or 'negative seven' into an int."""
    try:
        value = float(text)
    except ValueError:
        value = None
    if value is not None:
        if not value.is_integer():
            raise ValueError(f"'{text}' is not a whole number")
        return int(value)

    words = text.lower().split()

    # word2number ignores signs, so handle "negative" / "minus" ourselves
    sign = 1
    if words and words[0] in NEGATIVE_WORDS:
        sign = -1
        words = words[1:]

    words = [DIGIT_TO_WORD.get(w, w) for w in words]
    cleaned = " ".join(words).replace(" and ", " ").replace(" and", "")
    try:
        return sign * w2n.word_to_num(cleaned)
    except (ValueError, IndexError) as e:
        raise ValueError(f"Could not parse '{text}' as a number: {e}")


def is_even(number: int) -> bool:
    return number % 2 == 0
