"""tokenlab — 「LLM 토큰 이코노미」 실습 도우미

이 과정의 교시 코드는 이 파일의 함수 몇 개를 함께 씁니다.
코랩에서는 노트북 첫 칸이 이 파일을 내려받습니다.

  PRICES                    모델별 단가표(100만 토큰당 달러). 연습 단가와 실제 모델 단가가 함께 있습니다.
  cost_of(usage)            사용량(usage) 한 건의 비용(달러)
  ask(system, user, ...)    모델을 한 번 부르고 (답 글자, usage) 를 돌려줍니다
  chat(system, messages, …) 대화 전체를 보내 다음 답을 받습니다
  count_tokens(text, ...)   보내기 전에 입력 토큰 수를 셉니다
  log_call(tag, usage)      호출 한 건을 CSV 한 줄로 남깁니다
  won(usd)                  달러를 원으로 바꿔 보여 줍니다(환율은 예시 값)
  load_text(name)           예제 글 자료(고객 응대 안내서)를 읽습니다
  load_rows(name)           예제 CSV 자료(고객 문의 · 한 달 사용량 기록)를 읽습니다

usage 는 세 회사의 응답을 같은 모양으로 맞춘 dict 입니다.
  {'model': 모델 이름, 'input': 캐시되지 않은 입력, 'cache_write': 캐시에 쓴 입력,
   'cache_read': 캐시에서 읽은 입력, 'output': 출력(사고 토큰 포함), 'simulated': 연습 모드 여부}

API 열쇠가 없으면 「연습 모드」로 움직입니다. 모델을 부르지 않고, 글자 수로 어림한 사용량을 돌려줍니다.
연습 모드의 토큰 수는 실제 토큰 수가 아닙니다. 계산 흐름을 따라가기 위한 값입니다.
"""
import csv
import hashlib
import os
import time
from pathlib import Path

# ── 1. 단가표 ────────────────────────────────────────────────────────────
# 단위: 100만 토큰당 달러(USD / MTok).
# 가격은 바뀝니다. 실제 모델의 값은 PRICES_CHECKED 날짜에 각 회사 가격 페이지에서 옮긴 것입니다.
# 계산하기 전에 가격 페이지를 열어 지금 값으로 고쳐 쓰세요.
PRICES_CHECKED = '2026-12-25'
PRICE_PAGES = {
    'claude': 'https://platform.claude.com/docs/en/about-claude/pricing',
    'chatgpt': 'https://developers.openai.com/api/docs/pricing',
    'gemini': 'https://ai.google.dev/gemini-api/docs/pricing',
}

PRICES = {
    # 연습 단가 — 계산이 쉬운 가상의 값입니다. 실제 모델의 가격이 아닙니다.
    'practice-small': {'in': 1.0, 'out': 5.0, 'cache_read': 0.1, 'cache_write': 1.25, 'cache_write_1h': 2.0},
    'practice-mid': {'in': 3.0, 'out': 15.0, 'cache_read': 0.3, 'cache_write': 3.75, 'cache_write_1h': 6.0},
    'practice-large': {'in': 15.0, 'out': 75.0, 'cache_read': 1.5, 'cache_write': 18.75, 'cache_write_1h': 30.0},
    # Claude — 가격 페이지의 Model pricing 표(확인일 PRICES_CHECKED)
    'claude-haiku-5-5': {'in': 0.10, 'out': 0.50, 'cache_read': 0.01, 'cache_write': 0.125, 'cache_write_1h': 0.20},
    'claude-sonnet-5-6': {'in': 2.0, 'out': 10.0, 'cache_read': 0.10, 'cache_write': 2.50, 'cache_write_1h': 4.0},
    'claude-opus-5-6': {'in': 4.0, 'out': 20.0, 'cache_read': 0.20, 'cache_write': 5.0, 'cache_write_1h': 8.0},
    # ChatGPT(OpenAI) — 가격 페이지의 Standard 표, 짧은 문맥(확인일 PRICES_CHECKED). 긴 캐시는 12시간(쓰기 2.5배)
    'gpt-6-luna': {'in': 0.10, 'out': 0.50, 'cache_read': 0.01, 'cache_write': 0.125, 'cache_write_1h': 0.25},
    'gpt-6.2-sol': {'in': 2.0, 'out': 10.0, 'cache_read': 0.10, 'cache_write': 2.50, 'cache_write_1h': 5.0},
    'gpt-6.3-astra': {'in': 8.0, 'out': 40.0, 'cache_read': 0.40, 'cache_write': 10.0, 'cache_write_1h': 20.0},
    # Gemini — 가격 페이지의 Standard · 유료 표(확인일 PRICES_CHECKED). 캐시 쓰기에 덧붙는 값이 없어 입력 단가와 같게 둔다.
    # (가격 페이지 예고: 2027-01-12 부터 Gemini 4 는 캐시 쓰기가 입력 단가의 1.25배)
    'gemini-3.5-flash-lite': {'in': 0.30, 'out': 2.50, 'cache_read': 0.03, 'cache_write': 0.30, 'cache_write_1h': 0.30},
    'gemini-helium': {'in': 1.50, 'out': 7.50, 'cache_read': 0.075, 'cache_write': 1.50, 'cache_write_1h': 1.50},
    'gemini-4-neon': {'in': 3.0, 'out': 15.0, 'cache_read': 0.15, 'cache_write': 3.0, 'cache_write_1h': 3.0},
}
BATCH_DISCOUNT = 0.5      # 배치 처리는 절반 값(세 회사 모두, 확인일 PRICES_CHECKED)
WON_PER_USD = 1400        # 예시 환율입니다. 계산할 때의 환율로 바꿔 쓰세요.


def cost_of(usage, price=None, batch=False, long_cache=False):
    """usage 한 건의 비용(달러). price 를 주지 않으면 usage['model'] 로 PRICES 에서 찾는다."""
    p = price or PRICES[usage['model']]
    write = p['cache_write_1h'] if long_cache else p['cache_write']
    usd = (usage.get('input', 0) * p['in']
           + usage.get('cache_write', 0) * write
           + usage.get('cache_read', 0) * p['cache_read']
           + usage.get('output', 0) * p['out']) / 1_000_000
    return usd * (BATCH_DISCOUNT if batch else 1.0)


def won(usd, rate=None):
    """달러를 원으로. 예: won(0.0123) → '17원'"""
    value = usd * (rate or WON_PER_USD)
    return (format(round(value), ',') if value >= 10 else format(value, '.2f')) + '원'


def total_input(usage):
    """모델이 읽은 입력 전체 = 캐시되지 않은 입력 + 캐시에 쓴 입력 + 캐시에서 읽은 입력"""
    return usage.get('input', 0) + usage.get('cache_write', 0) + usage.get('cache_read', 0)


# ── 2. 열쇠와 모델 ────────────────────────────────────────────────────────
KEY_NAMES = {'claude': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY', 'chatgpt': 'OPENAI_API_KEY'}
# 모델 이름은 자주 바뀝니다. 「없는 모델」 오류가 나면 각 회사의 모델 목록에서 지금 쓸 수 있는 이름으로 바꿉니다.
MODELS = {
    'claude': {'small': 'claude-haiku-5-5', 'mid': 'claude-sonnet-5-6', 'large': 'claude-opus-5-6'},
    'chatgpt': {'small': 'gpt-6-luna', 'mid': 'gpt-6.2-sol', 'large': 'gpt-6.3-astra'},
    'gemini': {'small': 'gemini-3.5-flash-lite', 'mid': 'gemini-helium', 'large': 'gemini-4-neon'},
}
PROVIDER = 'claude'       # 'claude' · 'gemini' · 'chatgpt'


def get_key(provider):
    """API 열쇠를 환경 변수 → 코랩의 보안 비밀 순서로 찾는다. 없으면 None(연습 모드)."""
    name = KEY_NAMES[provider]
    key = os.environ.get(name)
    if not key:
        try:
            from google.colab import userdata
            key = userdata.get(name)
        except Exception:
            key = None
    if key:
        os.environ[name] = key
    return key or None


def has_key(provider=None):
    return get_key(provider or PROVIDER) is not None


def model_of(size='mid', provider=None):
    """크기(small · mid · large)로 모델 이름을 찾는다. 모델 이름을 그대로 줘도 된다."""
    table = MODELS[provider or PROVIDER]
    return table.get(size, size)


# ── 3. 연습 모드 — 열쇠 없이 흐름을 따라가기 위한 어림 ──────────────────────────
def rough_tokens(text):
    """글자 수로 어림한 토큰 수. 한글 · 한자는 한 글자를 1, 그 밖의 글자는 네 글자를 1 로 센다.
    실제 토크나이저의 결과가 아니다. 정확한 수는 count_tokens() 가 API 로 센다."""
    text = text or ''
    wide = sum(1 for ch in text if ord(ch) > 0x2E7F)
    return wide + (len(text) - wide + 3) // 4


CACHE_MIN_TOKENS = 512    # 이보다 짧은 앞부분은 캐시되지 않는다(모델마다 다르다 — 2부 1교시)
CACHE_TTL_SECONDS = 300   # 기본 캐시는 5분 동안 유지된다
_sim_cache = {}           # 연습 모드의 캐시: 앞부분의 지문 → 마지막으로 쓰거나 읽은 시각


def _text_of(content):
    if isinstance(content, str):
        return content
    return '\n'.join(part.get('text', '') if isinstance(part, dict) else str(part) for part in content)


def sim_usage(model, system, messages, max_tokens, cache=False, cache_tail=False, now=None):
    """연습 모드의 사용량 어림. 캐시는 「앞에서부터 글자 하나까지 같은 부분」만 읽는다는 규칙을 흉내 낸다.
    cache: system 끝에 캐시 표시. cache_tail: 마지막 메시지 끝에도 캐시 표시(대화가 길어질 때)."""
    now = time.time() if now is None else now
    sizes = [rough_tokens(system)] + [rough_tokens(_text_of(m['content'])) for m in messages]
    total = sum(sizes)
    last_user = _text_of(messages[-1]['content']) if messages else ''
    out = min(max_tokens, max(20, rough_tokens(last_user) // 2))
    usage = {'model': model, 'input': total, 'cache_write': 0, 'cache_read': 0, 'output': out, 'simulated': True}
    if not (cache or cache_tail):
        return usage
    # 앞부분마다 지문을 만든다: [system], [system + 메시지 1], [system + 메시지 1 + 2] …
    marks, running, digest = [], 0, hashlib.sha256(model.encode('utf-8'))
    for size, text in zip(sizes, [system] + [m['role'] + ':' + _text_of(m['content']) for m in messages]):
        digest.update(b'\x00' + text.encode('utf-8'))
        running += size
        marks.append((digest.hexdigest(), running))
    ends = ([0] if cache else []) + ([len(marks) - 1] if cache_tail else [])   # 캐시 표시가 놓인 곳
    read = 0
    for mark, size in marks[:max(ends) + 1]:
        if size >= CACHE_MIN_TOKENS and mark in _sim_cache and now - _sim_cache[mark] < CACHE_TTL_SECONDS:
            read = size                       # 가장 긴 일치 부분까지 읽는다
            _sim_cache[mark] = now            # 읽으면 유지 시간이 다시 시작된다
    covered = marks[max(ends)][1]
    write = covered - read if covered >= CACHE_MIN_TOKENS else 0
    for i in ends:
        if marks[i][1] >= CACHE_MIN_TOKENS:
            _sim_cache[marks[i][0]] = now
    usage.update(input=total - read - write, cache_read=read, cache_write=write)
    return usage


def _simulate(system, messages, model, max_tokens, cache, cache_tail=False):
    usage = sim_usage(model, system, messages, max_tokens, cache, cache_tail)
    last = [line for line in _text_of(messages[-1]['content']).strip().split('\n') if line.strip()]
    text = '[연습 모드] 「' + (last[-1][:40] if last else '') + '」 에 대한 답이 여기에 옵니다.'
    return text, usage


# ── 4. 세 회사의 usage 를 같은 모양으로 ─────────────────────────────────────
def usage_from_claude(response, model=None):
    u = response.usage
    return {'model': model or response.model, 'input': u.input_tokens or 0,
            'cache_write': getattr(u, 'cache_creation_input_tokens', 0) or 0,
            'cache_read': getattr(u, 'cache_read_input_tokens', 0) or 0,
            'output': u.output_tokens or 0, 'simulated': False}


def usage_from_chatgpt(response, model=None):
    u = response.usage
    detail = getattr(u, 'input_tokens_details', None)
    cached = getattr(detail, 'cached_tokens', 0) or 0
    written = getattr(detail, 'cache_write_tokens', 0) or 0
    # input_tokens 는 캐시 읽기 · 캐시 쓰기를 포함한 전체다. 두 몫을 빼서 나눠 적는다.
    return {'model': model or response.model, 'input': (u.input_tokens or 0) - cached - written, 'cache_write': written,
            'cache_read': cached, 'output': u.output_tokens or 0, 'simulated': False}


def usage_from_gemini(response, model):
    u = response.usage_metadata
    cached = getattr(u, 'cached_content_token_count', 0) or 0
    thoughts = getattr(u, 'thoughts_token_count', 0) or 0
    # prompt_token_count 는 캐시된 토큰을 포함한 전체다. 사고 토큰은 출력으로 과금된다.
    return {'model': model, 'input': (u.prompt_token_count or 0) - cached, 'cache_write': 0,
            'cache_read': cached, 'output': (u.candidates_token_count or 0) + thoughts, 'simulated': False}


# ── 5. 모델 부르기 ────────────────────────────────────────────────────────
def _ask_claude(system, messages, model, max_tokens, cache, effort, cache_tail=False):
    import anthropic
    client = anthropic.Anthropic(api_key=get_key('claude'))
    system_blocks = [{'type': 'text', 'text': system}]
    extra = {}
    if cache:
        # 여기까지(system 끝까지)를 캐시에 쓴다. 다음 요청의 앞부분이 글자 하나까지 같으면 읽는다.
        system_blocks[0]['cache_control'] = {'type': 'ephemeral'}
    if cache_tail:
        # 대화 끝에도 캐시 표시를 자동으로 둔다. 대화가 길어지면 표시가 따라 움직인다.
        extra['cache_control'] = {'type': 'ephemeral'}
    if effort:
        extra['output_config'] = {'effort': effort}
    r = client.messages.create(model=model, max_tokens=max_tokens, system=system_blocks, messages=messages, **extra)
    text = '(모델이 답하기를 거절했습니다)' if r.stop_reason == 'refusal' else ''.join(
        b.text for b in r.content if b.type == 'text')
    return text, usage_from_claude(r, model)


def _ask_chatgpt(system, messages, model, max_tokens, cache, effort, cache_tail=False):
    from openai import OpenAI
    client = OpenAI(api_key=get_key('chatgpt'))
    # 되풀이되는 지시는 input 첫머리의 developer 메시지에 둔다(앞부분이 같아야 캐시가 맞는다).
    r = client.responses.create(
        model=model, max_output_tokens=max_tokens,
        input=[{'role': 'developer', 'content': [{'type': 'input_text', 'text': system}]},
               *messages])
    return r.output_text, usage_from_chatgpt(r, model)


def _ask_gemini(system, messages, model, max_tokens, cache, effort, cache_tail=False):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=get_key('gemini'))
    r = client.models.generate_content(
        model=model, contents=_text_of(messages[-1]['content']) if len(messages) == 1 else '\n\n'.join(
            m['role'] + ': ' + _text_of(m['content']) for m in messages),
        config=types.GenerateContentConfig(system_instruction=system, max_output_tokens=max_tokens))
    return r.text or '', usage_from_gemini(r, model)


_ASK = {'claude': _ask_claude, 'chatgpt': _ask_chatgpt, 'gemini': _ask_gemini}


def chat(system, messages, model='mid', max_tokens=1024, cache=False, cache_tail=False, effort=None, provider=None):
    """대화 전체(messages)를 보내 다음 답을 받는다. (답 글자, usage) 를 돌려준다.
    messages: [{'role': 'user' | 'assistant', 'content': 글자}, …] — 마지막은 user 여야 한다.
    cache=True 면 system 끝에, cache_tail=True 면 대화 끝에도 캐시 표시를 둔다(Claude)."""
    provider = provider or PROVIDER
    name = model_of(model, provider)
    if not has_key(provider):
        return _simulate(system, messages, name, max_tokens, cache, cache_tail)
    return _ASK[provider](system, messages, name, max_tokens, cache, effort, cache_tail)


def ask(system, user, model='mid', max_tokens=1024, cache=False, effort=None, provider=None):
    """모델을 한 번 부른다. (답 글자, usage) 를 돌려준다.
    model: 'small' · 'mid' · 'large' 또는 모델 이름. cache=True 면 system 을 캐시에 쓴다(Claude).
    effort: 'low' · 'medium' · 'high' — 생각의 깊이(Claude). 열쇠가 없으면 연습 모드로 어림한다."""
    return chat(system, [{'role': 'user', 'content': user}], model, max_tokens, cache, False, effort, provider)


def count_tokens(text, model='mid', system=None, provider=None):
    """보내기 전에 입력 토큰 수를 센다. 모델을 돌리지 않는다. 열쇠가 없으면 글자 수로 어림한다."""
    provider = provider or PROVIDER
    name = model_of(model, provider)
    if not has_key(provider):
        return rough_tokens(text) + rough_tokens(system or '')
    if provider == 'claude':
        import anthropic
        client = anthropic.Anthropic(api_key=get_key('claude'))
        extra = {'system': system} if system else {}
        return client.messages.count_tokens(model=name, messages=[{'role': 'user', 'content': text}], **extra).input_tokens
    if provider == 'gemini':
        from google import genai
        client = genai.Client(api_key=get_key('gemini'))
        return client.models.count_tokens(model=name, contents=(system + '\n' if system else '') + text).total_tokens
    from openai import OpenAI
    client = OpenAI(api_key=get_key('chatgpt'))
    return client.responses.input_tokens.count(model=name, input=(system + '\n' if system else '') + text).input_tokens


# ── 예제 자료 ─────────────────────────────────────────────────────────────
# 가상의 회사 「늘봄상사」의 자료입니다. 학습용으로 지어낸 것이며 실제 회사의 자료가 아닙니다.
DATA_DIR = Path('data')
DATA_BASE = 'https://raw.githubusercontent.com/dreamitbiz/token-lab/main/data/'
DATA_FILES = ['handbook.md', 'questions.csv', 'usage_sample.csv']


def data_path(name):
    """예제 자료의 경로. 파일이 없으면 공개 리포에서 내려받는다."""
    path = DATA_DIR / name
    if not path.exists():
        import urllib.request
        path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(DATA_BASE + name, path)
    return path


def load_text(name='handbook.md'):
    """글 자료를 읽는다. handbook.md = 고객 응대 안내서(약 2,400자)"""
    return data_path(name).read_text(encoding='utf-8')


def load_rows(name='questions.csv'):
    """CSV 자료를 dict 의 목록으로 읽는다. questions.csv = 고객 문의 60건, usage_sample.csv = 한 달 사용량 기록"""
    with data_path(name).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


# ── 6. 사용량 기록 ────────────────────────────────────────────────────────
LOG_FIELDS = ['time', 'tag', 'model', 'input', 'cache_write', 'cache_read', 'output', 'usd', 'simulated']


def log_call(tag, usage, path='usage_log.csv', batch=False, when=None):
    """호출 한 건을 CSV 한 줄로 남긴다. tag 는 어느 업무의 호출인지 적는 이름표다."""
    row = {'time': when or time.strftime('%Y-%m-%d %H:%M:%S'), 'tag': tag, 'model': usage['model'],
           'input': usage.get('input', 0), 'cache_write': usage.get('cache_write', 0),
           'cache_read': usage.get('cache_read', 0), 'output': usage.get('output', 0),
           'usd': round(cost_of(usage, batch=batch), 8), 'simulated': usage.get('simulated', False)}
    file = Path(path)
    new = not file.exists()
    with file.open('a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)
    return row


def show(usage, label=''):
    """usage 한 건을 한 줄로 보여 준다."""
    mode = ' (연습 모드)' if usage.get('simulated') else ''
    print(f"{label}{usage['model']}{mode}  입력 {usage.get('input', 0):,} · 캐시 쓰기 {usage.get('cache_write', 0):,}"
          f" · 캐시 읽기 {usage.get('cache_read', 0):,} · 출력 {usage.get('output', 0):,}"
          f"  → ${cost_of(usage):.6f} ({won(cost_of(usage))})")
