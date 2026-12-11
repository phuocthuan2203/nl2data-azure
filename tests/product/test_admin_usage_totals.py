from app.product.admin.service import _token_total


def measurement(attempts, *, incomplete=0, missing=False):
    return {'attempts': attempts, 'missing_usage_events': missing,
            'usage': {'incomplete_invocations': incomplete, 'unknown_kind_invocations': 0, 'unknown_status_attempts': 0}}


def attempt(kind, input_tokens, output_tokens, cached_tokens=None):
    return {'kind': kind, 'input_tokens': input_tokens, 'output_tokens': output_tokens,
            'cached_tokens': cached_tokens}


def test_recorded_attempts_include_retries_and_embedding_without_double_counting_cache():
    rows = [measurement([attempt('chat', 100, 10, 20), attempt('chat', 80, 8, 10),
                         attempt('embedding', 40, None)])]
    assert _token_total(rows, 'input_tokens') == {'value': 220, 'completeness': 'complete'}
    assert _token_total(rows, 'output_tokens') == {'value': 18, 'completeness': 'complete'}
    assert _token_total(rows, 'input_tokens', 'embedding')['value'] == 40


def test_partial_and_unavailable_are_independent_per_field():
    rows = [measurement([attempt('chat', 100, None), attempt('chat', None, 7)])]
    assert _token_total(rows, 'input_tokens') == {'value': 100, 'completeness': 'partial'}
    assert _token_total(rows, 'output_tokens') == {'value': 7, 'completeness': 'partial'}
    assert _token_total(rows, 'cached_tokens') == {'value': None, 'completeness': 'unavailable'}
    assert _token_total([measurement([attempt('chat', 0, 0)], missing=True)], 'input_tokens') == {'value': 0, 'completeness': 'partial'}
    assert _token_total([], 'input_tokens') == {'value': None, 'completeness': 'unavailable'}
