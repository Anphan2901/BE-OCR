import re
import os
import unicodedata
from symspellpy import SymSpell, Verbosity
import math
from difflib import SequenceMatcher

# SymSpell singleton
_sym_spell = None

# Phrase dictionary singleton
_phrase_dict = None

def normalize_input(text: str) -> str:
    """
    Chuẩn hóa text: Unicode NFC + Uppercase + Clean quotes
    Bước BẮT BUỘC trước khi sửa lỗi chính tả
    """
    if not text:
        return text
    
    # Unicode normalization (NFC)
    text = unicodedata.normalize("NFC", text)
    
    # Convert to uppercase
    text = text.upper()
    
    # Clean quotes
    text = text.replace("'", "'")
    text = text.replace("'", "'")
    text = text.replace(""", '"')
    text = text.replace(""", '"')
    
    return text


def get_phrase_dict():
    """Load phrase dictionary for common Vietnamese phrases"""
    global _phrase_dict
    if _phrase_dict is None:
        try:
            print("🔧 [PhraseDict] Loading phrase dictionary...")
            _phrase_dict = []
            
            # Path to phrase dictionary
            phrase_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
                "assets",
                "vietnamese_phrases.txt"
            )
            
            if os.path.exists(phrase_path):
                with open(phrase_path, 'r', encoding='utf-8') as f:
                    for line in f:
                        phrase = line.strip()
                        if phrase:
                            _phrase_dict.append(phrase.upper())
                print(f"✅ [PhraseDict] Loaded {len(_phrase_dict)} phrases")
            else:
                # Create default phrases if file doesn't exist
                default_phrases = [
                    "SỨC KHỎE CỘNG ĐỒNG",
                    "GẮN LIỀN VỚI",
                    "BẢO HIỂM Y TẾ",
                    "TOÀN DÂN",
                    "Y TẾ",
                    "BẢO HIỂM",
                    "CỘNG ĐỒNG",
                    "SỨC KHỎE"
                ]
                _phrase_dict = default_phrases
                print(f"✅ [PhraseDict] Using {len(_phrase_dict)} default phrases")
        except Exception as e:
            print(f"⚠️ [PhraseDict] Failed to load: {e}")
            _phrase_dict = []
    
    return _phrase_dict


def get_symspell():
    """Load SymSpell with Vietnamese dictionary (40K+ words)"""
    global _sym_spell
    if _sym_spell is None:
        try:
            print("🔧 [SpellChecker] Loading SymSpell Vietnamese dictionary...")
            _sym_spell = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
            
            # Path to Vietnamese dictionary
            dict_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
                "assets",
                "vietnamese_dict.txt"
            )
            
            if os.path.exists(dict_path):
                _sym_spell.load_dictionary(dict_path, term_index=0, count_index=1, separator=" ")
                print(f"✅ [SpellChecker] Loaded {_sym_spell.word_count} Vietnamese words")
            else:
                print(f"⚠️ [SpellChecker] Dictionary not found: {dict_path}")
                _sym_spell = False
        except Exception as e:
            print(f"⚠️ [SpellChecker] Failed to load SymSpell: {e}")
            _sym_spell = False
    
    return _sym_spell if _sym_spell is not False else None


def correct_phrases(text: str) -> tuple[str, list]:
    """
    Sửa lỗi theo cụm (phrase) trước khi sửa từ đơn
    Returns: (corrected_text, errors)
    """
    corrected_text = text
    errors = []
    phrases = get_phrase_dict()
    
    if not phrases:
        return corrected_text, errors
    
    words = text.split()
    if len(words) < 2:
        return corrected_text, errors
    
    # OPTIMIZED: Try n-grams from 5 to 2 words, but limit iterations
    # Use simple string matching first, only calculate edit distance if needed
    i = 0
    max_iterations = len(words) * 10  # Safety limit
    iterations = 0
    
    while i < len(words) and iterations < max_iterations:
        iterations += 1
        best_match = None
        best_n = 0
        best_similarity = 0.7  # Higher threshold for better performance
        
        # Try phrases of different lengths starting at position i (max 3 words for speed)
        for n in range(min(3, len(words) - i), 1, -1):  # Reduced from 5 to 3
            phrase_candidate = " ".join(words[i:i+n])
            
            # Quick string matching first
            for correct_phrase in phrases:
                # Quick length check
                if abs(len(phrase_candidate) - len(correct_phrase)) > len(correct_phrase) * 0.4:
                    continue
                
                # Quick prefix/suffix check
                if phrase_candidate[0] != correct_phrase[0]:
                    continue
                
                # Calculate similarity (faster than edit distance)
                similarity = SequenceMatcher(None, phrase_candidate, correct_phrase).ratio()
                
                if similarity > best_similarity:
                    # Only calculate edit distance if similarity is very good
                    if similarity > 0.75:  # High confidence, skip edit distance
                        best_similarity = similarity
                        best_match = correct_phrase
                        best_n = n
                    else:
                        # Lower confidence, check edit distance
                        edit_dist = _simple_edit_distance(phrase_candidate, correct_phrase)
                        max_dist = max(len(phrase_candidate), len(correct_phrase)) // 3
                        
                        if edit_dist <= max_dist:
                            best_similarity = similarity
                            best_match = correct_phrase
                            best_n = n
        
        if best_match:
            # Replace phrase
            start_pos = len(" ".join(words[:i]))
            if start_pos > 0:
                start_pos += 1
            
            # Reconstruct text with replacement
            new_words = words[:i] + best_match.split() + words[i+best_n:]
            corrected_text = " ".join(new_words)
            
            errors.append({
                "phrase": " ".join(words[i:i+best_n]),
                "corrected": best_match,
                "position": start_pos,
                "method": "phrase_dict"
            })
            
            # Update words and skip past the replaced phrase
            words = new_words
            i += len(best_match.split())
        else:
            i += 1
    
    return corrected_text, errors


def _simple_edit_distance(s1: str, s2: str) -> int:
    """Simple edit distance calculation"""
    if len(s1) < len(s2):
        return _simple_edit_distance(s2, s1)
    
    if len(s2) == 0:
        return len(s1)
    
    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    
    return previous_row[-1]


def spell_check_vietnamese(text):
    """
    NEW PIPELINE:
    1. Normalize (Unicode + Uppercase)
    2. Phrase dictionary correction
    3. Word-level SymSpell
    4. PHOBERT sentence-level rescoring
    """
    if not text or not isinstance(text, str):
        return {
            "original_text": text or "",
            "corrected_text": text or "",
            "errors": [],
            "error_count": 0
        }
    
    original_text = text
    
    # STEP 1: NORMALIZE (BẮT BUỘC)
    normalized_text = normalize_input(text)
    
    # STEP 2: PHRASE CORRECTION
    corrected_text, phrase_errors = correct_phrases(normalized_text)
    all_errors = phrase_errors.copy()
    
    sym_spell = get_symspell()
    
    if not sym_spell:
        return {
            "original_text": original_text,
            "corrected_text": corrected_text,
            "errors": all_errors,
            "error_count": len(all_errors),
            "message": "SymSpell chưa sẵn sàng, chỉ áp dụng phrase correction"
        }
    
    try:
        # STEP 3: WORD-LEVEL SYMSPELL CORRECTION
        # Extract words from phrase-corrected text
        words = re.findall(r'\b[\w\u00C0-\u1EF9]+\b', corrected_text)
        
        for word in words:
            # Skip very short words, numbers
            if len(word) <= 2 or word.isdigit():
                continue
            
            # Skip uppercase acronyms only if very short (<= 3) to avoid skipping OCR errors
            if word.isupper() and len(word) <= 3:
                continue
            
            word_lower = word.lower()
            
            # Get current word frequency
            current_freq = 0
            current_lookup = sym_spell.lookup(word_lower, Verbosity.CLOSEST, max_edit_distance=0)
            if current_lookup:
                current_freq = current_lookup[0].count
            
            # Get suggestions
            suggestions = sym_spell.lookup(word_lower, Verbosity.TOP, max_edit_distance=2)
            
            # If no suggestions or word is already correct, skip
            if not suggestions:
                continue
            
            # If first suggestion is the same as word (exact match in dict), 
            # still check if there are better alternatives for OCR errors
            exact_match_in_dict = (suggestions[0].term == word_lower)
            
            if exact_match_in_dict:
                # Word exists in dictionary, but might still be OCR error
                # Check if there are better alternatives
                if len(suggestions) > 1:
                    # Find best alternative with edit distance <= 1
                    best_alt = None
                    for alt in suggestions[1:]:
                        if alt.distance <= 1:
                            # If alternative is significantly more common (2x), use it
                            if alt.count > current_freq * 2:
                                if best_alt is None or alt.count > best_alt.count:
                                    best_alt = alt
                    
                    if best_alt:
                        suggestions = [best_alt]  # Use the best alternative
                    else:
                        # Keep alternatives for PHOBERT evaluation
                        suggestions = suggestions[1:] if len(suggestions) > 1 else []
                else:
                    suggestions = []
            
            # If no suggestions after processing, skip SymSpell
            if not suggestions:
                continue  # No suggestions available, skip this word
            
            # At this point, suggestions is guaranteed to have at least one element
            best_match = suggestions[0]
            
            # Decision logic: Statistical comparison
            # Only correct if suggestion is MUCH more common (10x frequency)
            # AND edit distance is small (1-2)
            
            should_correct = False
            
            if best_match.distance == 1:  # Very close typo
                if current_freq == 0:  # Word not in dictionary
                    if best_match.count > 50000:  # Suggestion is common (lowered threshold)
                        should_correct = True
                elif best_match.count > current_freq * 5:  # Suggestion 5x more common (lowered from 10x)
                    should_correct = True
            
            elif best_match.distance == 2:  # Moderate typo
                if current_freq == 0 and best_match.count > 200000:  # High confidence needed (lowered threshold)
                    should_correct = True
            
            if should_correct:
                correct_word = best_match.term
                
                # Preserve original case
                if word.isupper():
                    correct_word = correct_word.upper()
                elif word[0].isupper() and len(word) > 1:
                    # Mixed case: preserve first letter case
                    correct_word = correct_word.capitalize()
                
                # Replace in text
                pattern = re.compile(re.escape(word), re.IGNORECASE)
                match = pattern.search(corrected_text)
                if match:
                    corrected_text = corrected_text[:match.start()] + correct_word + corrected_text[match.end():]
                    
                    all_errors.append({
                        "word": word,
                        "corrected": correct_word,
                        "position": match.start(),
                        "original_freq": current_freq,
                        "suggestion_freq": best_match.count,
                        "distance": best_match.distance,
                        "confidence_ratio": round(best_match.count / max(current_freq, 1), 2),
                        "method": "symspell"
                    })
            # Skip PHOBERT in word-level loop - too slow
            # PHOBERT will be used at sentence level only
            pass
        
        # STEP 4: PHOBERT SENTENCE-LEVEL RESCORING (OPTIONAL - DISABLED FOR PERFORMANCE)
        # PHOBERT is very slow, only use if really needed
        # For now, skip to improve performance
        final_text = corrected_text
        
        return {
            "original_text": original_text,
            "corrected_text": final_text,
            "errors": all_errors,
            "error_count": len(all_errors),
            "method": "pipeline"
        }
        
    except Exception as e:
        print(f"❌ [SpellChecker] Error: {e}")
        import traceback
        traceback.print_exc()
        return {
            "original_text": original_text if 'original_text' in locals() else text,
            "corrected_text": corrected_text if 'corrected_text' in locals() else text,
            "errors": all_errors if 'all_errors' in locals() else [],
            "error_count": len(all_errors) if 'all_errors' in locals() else 0,
            "error": str(e)
        }

def preprocess_image(image):
    pass

def postprocess_text(text):
    pass


# --- PhoBERT helpers ---
_phobert_model = None
_phobert_tokenizer = None

def get_phobert():
    """Lazy-load PhoBERT model and tokenizer. Returns (model, tokenizer) or (None, None)."""
    global _phobert_model, _phobert_tokenizer
    if _phobert_model is None:
        try:
            from transformers import AutoTokenizer, AutoModelForMaskedLM
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
            print(f"🔧 [PhoBERT] Loading PhoBERT on {device}...")
            _phobert_tokenizer = AutoTokenizer.from_pretrained("vinai/phobert-base", use_fast=False)
            _phobert_model = AutoModelForMaskedLM.from_pretrained("vinai/phobert-base").to(device).eval()
            print("✅ [PhoBERT] Loaded phobert-base")
        except Exception as e:
            print(f"⚠️ [PhoBERT] Failed to load PhoBERT: {e}")
            _phobert_model = False
            _phobert_tokenizer = None

    if _phobert_model is False:
        return (None, None)
    return (_phobert_model, _phobert_tokenizer)


def phobert_score(sentence):
    """Compute a pseudo log-likelihood score for `sentence` using PhoBERT Masked-LM.
    Higher is better. Returns float or None if model unavailable.
    Note: relatively slow on CPU; use sparingly and limit context length.
    """
    model, tokenizer = get_phobert()
    if not model or not tokenizer:
        return None

    try:
        import torch, math

        device = next(model.parameters()).device
        # tokenize and move to device
        ids = tokenizer.encode(sentence, return_tensors="pt")
        ids = ids.to(device)

        nll = 0.0
        # mask each non-special token and accumulate negative log-probability
        with torch.no_grad():
            seq_len = ids.size(1)
            # avoid extremely long contexts
            max_tokens = 128
            if seq_len > max_tokens:
                ids = ids[:, :max_tokens]
                seq_len = ids.size(1)

            for i in range(1, seq_len - 1):
                masked = ids.clone()
                masked[0, i] = tokenizer.mask_token_id
                outputs = model(masked)
                logits = outputs.logits[0, i]
                prob = torch.softmax(logits, dim=-1)[ids[0, i]]
                nll += -math.log(prob.item() + 1e-12)

        return -nll
    except Exception:
        return None
