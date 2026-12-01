from logging import getLogger
from os.path import abspath, expanduser
from typing import List

from CloudHarvestCorePluginManager.decorators import REGISTRY

logger = getLogger('harvest')
DEFAULT_PLUGIN_FILE = abspath(expanduser('./app/plugins.txt'))

PLUGIN_PREFIX = "CloudHarvest"

# Order of operations is:
# generate_plugins_file() -> install_plugins() -> load_plugins() -> register_templates()


def load_plugins():
    import importlib
    import pkgutil
    from collections import deque

    importlib.invalidate_caches()

    def active_site_packages():
        """
        Return site-packages directories present on the active import path.
        """

        from os.path import realpath
        import site
        import sys

        import_paths = {realpath(path or '.') for path in sys.path}
        candidates = [*site.getsitepackages(), site.getusersitepackages()]

        return [
            path for path in candidates
            if realpath(path) in import_paths
        ]

    # Scan all site-packages directories for packages that start with the PLUGIN_PREFIX
    pending = deque(
        info.name
        for info in pkgutil.iter_modules(active_site_packages())
        if info.ispkg and info.name.startswith(PLUGIN_PREFIX)
    )
    visited = set()
    failures = {}

    while pending:
        module_name = pending.popleft()
        if module_name in visited:
            continue
        visited.add(module_name)

        try:
            module = importlib.import_module(module_name)
        except Exception as exc:
            logger.exception(f"Failed to import plugin module {module_name}")
            failures[module_name] = exc
            continue

        # Packages can contain further packages and modules.
        if hasattr(module, "__path__"):
            try:
                children = pkgutil.iter_modules(
                    module.__path__, prefix=f"{module_name}."
                )
                pending.extend(info.name for info in children)
            except Exception as exc:
                logger.exception(f"Failed to enumerate package {module_name}")
                failures[module_name] = exc

    return failures


def generate_plugins_file(plugins: List[dict], file_path: str = DEFAULT_PLUGIN_FILE):
    """
    Populates the plugins.txt file with the plugins to install

    Arguments
    plugins (List[dict]) - the plugins to write to the file
    file_path (str, optional) - the file path to write the plugins to
    """

    path = abspath(expanduser(file_path or DEFAULT_PLUGIN_FILE))

    # Make sure the target directory exists
    from pathlib import Path
    from os import sep
    p = Path(sep.join((path).split(sep)[0:-1]))
    p.parent.mkdir(parents=True, exist_ok=True)

    with open(path, 'w') as plugins_file:
        for plugin in plugins:

            # Check if the plugin is a git repository or a URL
            from re import compile

            git_pattern = compile(r'^(git\+|)(http|https)://')
            if git_pattern.match(plugin['url_or_package_name']):
                # Get the package name from the URL
                package_name = plugin['url_or_package_name'].split('/')[-1].split('.')[0]

                if 'git+' not in plugin['url_or_package_name']:
                    url = f'git+{plugin["url_or_package_name"]}'

                else:
                    url = plugin["url_or_package_name"]

                branch_name = plugin.get('branch') or 'master'
                output_string = f'{package_name} @ {url}@{branch_name}\n'

            else:
                output_string = plugin['url_or_package_name']

            plugins_file.write(output_string)
            logger.debug(f'Plugin {output_string} written to {path}')


def install_plugins(quiet: bool = False, file_path: str = DEFAULT_PLUGIN_FILE):
    """
    Installs the plugins in the plugins.txt file.

    Arguments
    quiet (bool, optional) - whether to install the plugins quietly
    file_path (str, optional) - the file path to read the plugins from
    """

    path = abspath(expanduser(file_path or DEFAULT_PLUGIN_FILE))

    # Make sure the target file exists
    from os.path import exists
    if not exists(path):
        logger.error(f'Plugins file not found at {path}')
        return

    from subprocess import run
    command = ['pip', 'install', '-r', path]

    if quiet:
        command.append('--quiet')

    execution = run(command)

    if execution.returncode == 0:
        logger.info('Plugins installed successfully')

    else:
        logger.error('Error installing plugins')


def read_plugins_file(file_path: str = DEFAULT_PLUGIN_FILE):
    """
    Reads the plugins.txt file and returns the list of plugins.

    Arguments
    file_path (str, optional) - the file path to read the plugins from
    """

    path = abspath(expanduser(file_path or DEFAULT_PLUGIN_FILE))

    with open(path) as plugins_file:
        plugins = [
            line.strip()
            for line in plugins_file.readlines()
        ]

    result = []

    for plugin in plugins:
        if 'git+' in plugin:
            plugin_split = plugin.split('@')
            url = plugin_split[1].replace('git+', '').strip()

            if len(plugin_split) > 2:
                branch = plugin_split[2].strip()

            else:
                branch = 'main'

            result.append({
                'url_or_package_name': url,
                'branch': branch
            })

        else:
            result.append({
                'url_or_package_name': plugin.replace('\n', '')
            })

    return result


def register_templates():
    """
    Scans the current project directory and all site-packages directories for template files and registers them in the
    Registry. Template files must be
        - In YAML format and have a '.yaml' extension.
        - Located in a package with the prefix 'CloudHarvest'.
        - Be located in a 'templates' directory of the package.

    Templates are named based on their directory path relative to the 'templates' directory. For example, a template file
    located at 'CloudHarvestPluginExample/templates/example.yaml' would be registered as 'example'.
    """

    import os
    import yaml
    import site

    templates_dict = {}

    def scan_directory(directory: str):
        for root_path, _, files in os.walk(directory):
            if 'templates' in root_path:
                for file in files:
                    if file.endswith('.yaml'):
                        file_path = os.path.join(root_path, file)
                        split_path = file_path.split(os.sep)
                        category_position = split_path.index('templates') + 1
                        category = split_path[category_position]
                        name = '.'.join(split_path[category_position + 1:]).replace('.yaml', '')
                        unique_name = f'{category}.{name}'

                        if templates_dict.get(unique_name):
                            logger.debug(f'Found duplicate template: {unique_name}')
                            continue

                        with (open(file_path, 'r') as yaml_file):
                            templates_dict[unique_name] = yaml.load(yaml_file, Loader=yaml.FullLoader)

    # Scan the current project directory
    scan_directory(os.getcwd())

    # Scan the site-packages directories
    for site_packages_path in site.getsitepackages():
        for root, dirs, _ in os.walk(site_packages_path):
            for dir_name in dirs:
                if dir_name.startswith('CloudHarvest'):
                    scan_directory(os.path.join(root, dir_name))

    # Register the located templates
    for template_name, template_data in templates_dict.items():

        # The first position in the template name is the category, and the rest is the registration name
        template_category = template_name.split('.')[0]
        template_registration_name = '.'.join(template_name.split('.')[1:])

        REGISTRY[(f'template_{template_category}', template_registration_name)] = {
            'category': f'template_{template_category}',
            'definition': template_data
        }

def find_plugin_objects(key: str = None, value: str = None, limit: int = None) -> dict:
    """
    Finds plugin objects in the REGISTRY based on the provided key and value. Provides a standardized way to search
    for plugin objects without directly accessing the REGISTRY.

    Arguments
    key (str) - the key to search for in the REGISTRY
    value (str) - the value to match for the given key
    limit (int) - the maximum number of results to return

    Returns
    A dictionary of matching plugins, where the keys are the plugin names and the values are the plugin data.
    """

    if not key or not value:
        raise ValueError("Both 'key' and 'value' must be provided to search for a plugin object.")

    if limit and isinstance(limit, int) and limit <= -1:
        raise ValueError("The 'limit' parameter must be zero, a positive integer, or None.")

    results = {
        k: v for k, v in REGISTRY.items()
        if v.get(key) == value
    }

    if isinstance(limit, int) and limit > 0:
        results = dict(list(results.items())[:limit])

    return results
