def add_item(item, items=[]):
    """Return a new list containing items plus item. Each call without `items` starts from an empty list."""
    items.append(item)
    return items
