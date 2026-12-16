def add_item(item, items=None):
    """Return a new list containing items plus item. Each call without `items` starts from an empty list."""
    items = list(items or [])
    items.append(item)
    return items
