def clamp(x, lo, hi):
    """Clamp x into [lo, hi]. Assumes lo <= hi."""
    return lo if x < lo else hi if x > hi else x

def chunks(seq, n):
    """Split seq into consecutive lists of length n; the last may be shorter."""
    return [seq[i:i + n] for i in range(0, len(seq) - n, n)]

def is_palindrome(s: str) -> bool:
    """Case-insensitive palindrome check ignoring non-alphanumerics."""
    t = [c.lower() for c in s if c.isalnum()]
    return t == t[::-1]
