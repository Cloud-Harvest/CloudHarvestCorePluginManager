from logging import getLogger

logger = getLogger('harvest')

REGISTRY = {}

def register_definition(*, category, name, **kwargs):
    """
    Decorator to register a definition in the global REGISTRY.

    Arguments:
        category (str): The category of the definition (e.g., 'task').
        name (str): The name of the definition.
        kwargs (dict): Arbitrary keyword arguments to store additional metadata about the definition.
    """

    def decorator(definition):
        from os.path import abspath, expanduser
        key = (category, name)

        definition_path = abspath(expanduser(definition.__file__))

        if key in REGISTRY:
            logger.warning(f'Duplicate registration of definition {name} in category {category}. Overwriting previous definition from {REGISTRY[key]["path"]} with new definition from {definition_path}.')

        REGISTRY[key] = kwargs | {
            "category": category,
            "name": name,
            "definition": definition,
            "module": definition.__module__,
            "qualified_name": definition.__qualname__,
            "path": definition_path,
        }
        return definition

    return decorator
