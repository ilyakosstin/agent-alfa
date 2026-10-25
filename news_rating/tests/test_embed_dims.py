"""Вектора разных моделей (разная размерность) не ломают оценку."""
from news_rating.embeddings import cosine


def test_cosine_of_different_dims_is_zero_not_crash():
    assert cosine([1.0, 0.0], [1.0, 0.0, 0.0]) == 0.0
    assert cosine([1.0, 0.0], [1.0, 0.0]) == 1.0
