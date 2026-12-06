from room import Problem


def order_by_acceptance(entries):
    ordered = tuple(sorted(entries, key=lambda entry: entry.receipt.accepted_sequence))
    sequences = [entry.receipt.accepted_sequence for entry in ordered]
    if any(sequence <= 0 for sequence in sequences) or len(sequences) != len(set(sequences)):
        raise Problem(409, 'invalid_acceptance_order', 'Formal acceptance sequences must be positive and unique')
    return ordered
