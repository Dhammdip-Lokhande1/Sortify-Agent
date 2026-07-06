# Spaced repetition scheduler for study sync and flashcard review intervals
def next_review_interval(difficulty_rating, previous_interval_days):
    if difficulty_rating >= 4:
        return 1  # review tomorrow
    else:
        return previous_interval_days * 2  # double the spacing