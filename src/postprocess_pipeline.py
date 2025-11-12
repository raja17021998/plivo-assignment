import json, time
import re
from typing import Dict, List
# Import Short-Circuiting helpers
from .rules import generate_candidates, is_valid_email, is_valid_number_indian 
from .ranker_onnx import PseudoLikelihoodRanker

# Constants for Question Mark Heuristic
HIGH_CONFIDENCE_WORDS = ['can','shall','will','could','would','is','are','do','does','did','should','hey','hello']

class PostProcessor:
    def __init__(self, names_lex_path: str, onnx_model_path: str = None, device: str = "cpu", max_length: int = 64):
        self.names_lex = [x.strip() for x in open(names_lex_path, 'r', encoding='utf-8').read().splitlines() if x.strip()]
        self.ranker = PseudoLikelihoodRanker(onnx_path=onnx_model_path, device=device, max_length=max_length)

    def process_one(self, text: str) -> str:
        cands = generate_candidates(text, self.names_lex)
        
        # --- [FINAL STRATEGY: SHORT-CIRCUITING V3] ---
        # Restore Run 3's latency performance, which was 0.49 ms.
        if len(cands) > 0:
            full_corrected_cand = cands[0]
            
            # Check 1: High-confidence structural fixes
            has_high_confidence_fix = is_valid_email(full_corrected_cand) or is_valid_number_indian(full_corrected_cand)

            # Check 2: Trust rule fixes if the change is minor (Run 3's aggressive check)
            is_minor_change = abs(len(full_corrected_cand) - len(text)) < 8

            if has_high_confidence_fix or is_minor_change:
                # Bypass the slow Ranker (Stage 2)
                return full_corrected_cand

        # Fallback to Ranker 
        best = self.ranker.choose_best(cands)
        
        # Simple punctuation heuristic:
        lower = best.lower().strip()
        if lower.endswith(('?', '.', ',')) is False:
            if lower.split()[0] in HIGH_CONFIDENCE_WORDS:
                best = best.rstrip() + '?'
            else:
                best = best.rstrip() + '.' 
        return best

def run_file(input_path: str, output_path: str, names_lex_path: str, onnx_model_path: str = None, device: str = "cpu", max_length: int = 64):
    pp = PostProcessor(names_lex_path, onnx_model_path=onnx_model_path, device=device, max_length=max_length)
    rows = [json.loads(line) for line in open(input_path, 'r', encoding='utf-8')]
    out = []
    for r in rows:
        pred = pp.process_one(r["text"])
        out.append({"id": r["id"], "text": pred})
    with open(output_path, 'w', encoding='utf-8') as f:
        for o in out:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")