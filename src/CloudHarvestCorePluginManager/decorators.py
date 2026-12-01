from logging import getLogger

logger = getLogger('harvest')

REGISTRY = {}

def register_definition(*, category, name, register_instances: bool = False, **arbitrary_metadata):
    """
    Decorator to register a definition in the global REGISTRY.

    Arguments:
        category (str): The category of the definition (e.g., 'task').
        name (str): The name of the definition.
        register_instances (bool, optional): If True, instances of the class will be automatically registered in the Registry. Defaults to False.
        arbitrary_metadata (dict): Arbitrary keyword arguments to store additional metadata about the definition.
    """

    def decorator(definition):
        from os.path import abspath, expanduser
        key = (category, name)

        if not key in REGISTRY:
            REGISTRY[key] = arbitrary_metadata | {
                "category": category,
                "name": name,
                "definition": definition,
                "instances": [],
                "module": getattr(definition, '__module__', ''),
                "qualified_name": getattr(definition, '__qualname__', ''),
                "path": abspath(expanduser(definition.__file__)) if hasattr(definition, '__file__') else None,
            }

            logger.debug(f'Registered definition: {category}.{name} from module {REGISTRY[key]["module"]} at path {REGISTRY[key]["path"]}')

        if register_instances:
            original_init = getattr(definition, '__init__', None)

            def new_init(self, *args, **kwargs):
                # Call the original __init__ method
                if original_init:
                    original_init(self, *args, **kwargs)

                # Add the instance to the Registry
                REGISTRY[key]["instances"].append(self)

            # Replace the class's __init__ method with the new one
            definition.__init__ = new_init

        # Return the class
        return definition

    return decorator
