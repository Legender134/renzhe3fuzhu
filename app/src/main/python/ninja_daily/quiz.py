"""Read-only local quiz matching; no guessing, learning, or network fallback.

OCR node ROIs and question headers are derived from pinned MR3A; see vendor
provenance. Matching is deliberately exact after harmless typography changes.
Numbers, punctuation, delimiters, case and word boundaries remain significant.
"""
import json
from pathlib import Path
import re

ROUND = re.compile(r'^\s*第\s*(?:10|[1-9])\s*/\s*10\s*问\s*[:：]?\s*')
OPTION = re.compile(r'^[A-Da-d]\s*[.、:)]\s*')
WIDTH = str.maketrans({chr(c):chr(c-0xFEE0) for c in range(0xFF01,0xFF5F)})
# Full-question OCR alias visually verified on 2026-09-06 MuMu frame
# expansion-033-q7.png: game text is 属于; OCR read 属干 (score 0.929).
# This is not a general character replacement or fuzzy matching rule.
QUESTION_ALIASES = {'以下哪个忍术是属干神乐·琳的?':'以下哪个忍术是属于神乐·琳的?'}


def normalize(text):
    # Fold only fullwidth ASCII and whitespace presentation. NFKC/case folding
    # or deleting punctuation can merge distinct choices (x²/x2, (2,3)/23).
    return re.sub(r'\s+',' ',text.translate(WIDTH)).strip()


def load_bank(root):
    rows = json.loads((Path(root)/'resource/data/老板娘问答.json').read_text('utf-8'))
    if not isinstance(rows,list) or not rows or any(
        not isinstance(row,dict) or any(not isinstance(row.get(k),str) or not row[k].strip()
                                        for k in ('问题','答案')) for row in rows):
        raise ValueError('本地问答题库格式错误')
    # Pinned MR3A contains one legacy undotted duplicate. The original canonical
    # row and the 2026-09-06 manual green-tick frame expansion-032-q6-manual-check.png
    # verify 善·达摩. Correct only that exact legacy pair, in memory; source bytes
    # and other conflicting answers remain unchanged and are still rejected.
    if {'问题':'恶达摩可以和下列哪个宝物组成套装？','答案':'善·达摩'} in rows:
        for row in rows:
            if row == {'问题':'恶达摩可以和下列哪个宝物组成套装?','答案':'善达摩'}:
                row['答案']='善·达摩'
    return rows


def select_answer(question, options, bank):
    question = ROUND.sub('',normalize(question),count=1)
    key = normalize(question)
    if not key: return None
    keys={key,QUESTION_ALIASES.get(key,key)}
    answers = {normalize(row['答案']) for row in bank if normalize(row['问题']) in keys}
    if len(answers) != 1: return None
    answer = answers.pop()
    matches = []
    for text, box in options:
        text = OPTION.sub('',normalize(text),count=1)
        if normalize(text) != answer or box is None: continue
        box = list(box)
        if len(box) != 4 or any(type(v) is not int for v in box): continue
        x,y,w,h = box
        if w <= 0 or h <= 0 or x < 610 or y < 320 or x+w > 1210 or y+h > 580: continue
        matches.append(box)
    return matches[0] if len(matches) == 1 else None


def make_recognition(root):
    from maa.custom_recognition import CustomRecognition
    from maa.define import OCRResult
    bank = load_bank(root)

    def items(detail):
        if not detail or not detail.hit: return []
        values=getattr(detail,'all_results',None) or detail.filtered_results
        if any(isinstance(v,OCRResult) and v.text and v.score < .8 for v in values):
            raise ValueError('问答OCR置信度不足，已停止，避免遗漏数字或否定词')
        return [(v.text,list(v.box)) for v in values
                if isinstance(v,OCRResult) and v.text and v.box is not None]

    class OfflineQuizAnswer(CustomRecognition):
        def __init__(self):
            super().__init__()
            self.answered_rounds=set()

        def analyze(self,context,argv):
            if argv.image is None: raise ValueError('问答截图为空，已停止')
            questions=items(context.run_recognition('离线问答题目OCR',argv.image))
            raw=''.join(t for t,b in sorted(questions,key=lambda v:(v[1][1]//12,v[1][0])))
            header=ROUND.match(normalize(raw))
            if not header:
                raise ValueError('问答题号或题目识别不完整，已停止')
            round_number=int(re.search(r'\d+',header.group()).group())
            if round_number in self.answered_rounds: return None
            options=items(context.run_recognition('离线问答选项OCR',argv.image))
            target=select_answer(raw,options,bank)
            if target is None:
                raise ValueError('本地题库或可见答案无法唯一精确匹配，已停止；请手动回答当前题目')
            self.answered_rounds.add(round_number)
            return CustomRecognition.AnalyzeResult(box=target,detail={'match':'local_exact'})
    return OfflineQuizAnswer()
