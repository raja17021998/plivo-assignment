import re
from typing import List
from rapidfuzz import process, fuzz

EMAIL_TOKEN_PATTERNS = [
    (r'\b\(?(at|@)\)?\b', '@'),
    (r'\b(dot)\b', '.'),
    (r'\s*@\s*', '@'),
    (r'\s*\.\s*', '.')
]

# --- CORE NORMALIZATION FUNCTIONS ---

def collapse_spelled_letters(s: str) -> str:
    """
    [IMPROVED LOGIC] Collapse sequences of single letters (email spelling).
    """
    tokens = s.split()
    out = []
    i = 0
    while i < len(tokens):
        j = i
        if len(tokens[i]) == 1 and tokens[i].isalpha():
            while j < len(tokens) and len(tokens[j]) == 1 and tokens[j].isalpha():
                j += 1
            
            if j - i > 1:
                out.append(''.join(tokens[i:j]))
                i = j
                continue
        
        out.append(tokens[i])
        i += 1
    return ' '.join(out)

def normalize_email_tokens(s: str) -> str:
    s2 = s
    s2 = collapse_spelled_letters(s2)
    for pat, rep in EMAIL_TOKEN_PATTERNS:
        s2 = re.sub(pat, rep, s2, flags=re.IGNORECASE)
    
    # 1. Remove spaces around @ and .
    s2 = re.sub(r'\s*([@\.])\s*', r'\1', s2)
    
    # [FINAL FIX for 0.0000 ACCURACY] Force collapse remaining spaces near @
    s2 = re.sub(r'(\w+)\s*(\@)', r'\1\2', s2) # Fixes "user @domain"
    s2 = re.sub(r'(\@)\s*(\w+)', r'\1\2', s2) # Fixes "@ domain"
    
    return s2

# Numbers: handle 'double nine', 'triple zero', 'oh' for zero
NUM_WORD = {
    'zero':'0','oh':'0','one':'1','two':'2','three':'3','four':'4','five':'5',
    'six':'6','seven':'7','eight':'8','nine':'9'
}

def words_to_digits(seq: List[str]) -> str:
    """Converts a sequence of number words/patterns (double/oh) to digits."""
    out = []
    i = 0
    while i < len(seq):
        tok = seq[i].lower()
        
        if tok in ('double','triple') and i+1 < len(seq):
            times = 2 if tok=='double' else 3
            nxt = seq[i+1].lower()
            if nxt in NUM_WORD:
                out.append(NUM_WORD[nxt]*times)
                i += 2
                continue
        
        if tok in NUM_WORD:
            out.append(NUM_WORD[tok])
            i += 1
        else:
            break
            
    return ''.join(out)

def normalize_numbers_spoken(s: str) -> str:
    """
    Replaces spoken digit sequences with digits.
    """
    tokens = s.split()
    out = []
    i = 0
    while i < len(tokens):
        best_match_len = 0
        longest_wd = ""
        
        for j in range(i + 1, min(i + 9, len(tokens) + 1)):
            wd = words_to_digits(tokens[i:j])
            
            if len(wd) >= 2 and len(wd) > len(longest_wd): 
                longest_wd = wd
                best_match_len = j - i

        if best_match_len > 0:
            out.append(longest_wd)
            i += best_match_len
        elif tokens[i].lower() in NUM_WORD:
             out.append(NUM_WORD[tokens[i].lower()])
             i += 1
        else:
            out.append(tokens[i])
            i += 1
            
    return ' '.join(out)

def indian_group(num_str):
    """Formats a number string with Indian digit grouping (x,xx,xxx)."""
    if not num_str.isdigit():
        return num_str
    x = num_str
    if len(x) <= 3: return x
    last3 = x[-3:]
    rest = x[:-3]
    parts = []
    while len(rest) > 2:
        parts.insert(0, rest[-2:])
        rest = rest[:-2]
    if rest: parts.insert(0, rest)
    return ','.join(parts + [last3])

def normalize_currency(s: str) -> str:
    """Handle ₹ currency formatting and Indian digit grouping."""
    s = re.sub(r'\b(rupees|rupee|rs)\b\s*', ' ₹', s, flags=re.IGNORECASE)
    
    def repl(m):
        raw = re.sub('[^0-9]', '', m.group(1)) 
        if not raw: return m.group(0)
        return '₹' + indian_group(raw)

    s = re.sub(r'₹\s*([0-9][0-9,\.]*)', repl, s) 
    
    return s


def correct_names_with_lexicon(s: str, names_lex: List[str], threshold: int = 90) -> str:
    """Fuzzy matching correction for tokens against a name lexicon."""
    tokens = s.split()
    out = []
    for t in tokens:
        best = process.extractOne(t, names_lex, scorer=fuzz.ratio)
        if best and best[1] >= threshold:
            out.append(best[0])
        else:
            out.append(t)
    return ' '.join(out)

# --- LATENCY HELPER FUNCTIONS (Used for Short-Circuiting) ---
def is_valid_email(s: str) -> bool:
    """Ultra-fast regex check for email pattern presence (x@y.z)."""
    return bool(re.search(r'\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b', s))

def is_valid_number_indian(s: str) -> bool:
    """Ultra-fast regex check for ₹ currency or long digit sequence (5+ digits) presence."""
    return bool(re.search(r'₹[\d,]+|\b\d{5,}\b', s))


# --- MINIMAL PUNCTUATION ---
def add_minimal_punctuation(s: str) -> str:
    """Adds a sentence-final period if none exists."""
    s = s.strip()
    if s and s[-1] not in ('.', '?', '!', '"', "'"):
        last_word = s.split()[-1] if s.split() else ''
        if not re.match(r'^[A-Z][a-z]*\.$', last_word):
             return s + '.'
    return s


# --- CANDIDATE GENERATION (Limit to 4) ---
def generate_candidates(text: str, names_lex: List[str]) -> List[str]:
    cands = set()
    t = text
    
    t1 = normalize_email_tokens(t)
    t1 = normalize_numbers_spoken(t)
    t1 = normalize_currency(t1)
    t1 = correct_names_with_lexicon(t1, names_lex)
    t1 = add_minimal_punctuation(t1)
    cands.add(t1)

    t2 = normalize_email_tokens(text)
    t2 = correct_names_with_lexicon(t2, names_lex)
    t2 = add_minimal_punctuation(t2)
    cands.add(t2)

    t3 = normalize_currency(normalize_numbers_spoken(text))
    t3 = add_minimal_punctuation(t3)
    cands.add(t3)

    t4 = correct_names_with_lexicon(text, names_lex)
    t4 = add_minimal_punctuation(t4)
    cands.add(t4)
    
    cands.add(add_minimal_punctuation(text))
    cands.add(text) 

    out = list(cands)   
    out = sorted(out, key=lambda x: len(x))[:4] 
    return out