import json
import re

import yaml


GROUPS = {
    'msys2': ('msys2/MSYS2-packages', 'MSYS'),
    'mingw': ('msys2/MINGW-packages', 'UCRT64'),
}

with open('packages.yml', encoding='utf-8') as stream:
    config = yaml.safe_load(stream)

matrix = []
for group, recipes in config.items():
    upstream, msystem = GROUPS[group]
    for pkgbase, options in recipes.items():
        options = {} if options is None else options
        vendored = options.get('vendored', False)
        if not re.fullmatch(r'[a-zA-Z0-9_+@][a-zA-Z0-9_+.@-]*', pkgbase) or type(vendored) is not bool:
            raise ValueError(f'Invalid package entry: {group}/{pkgbase}')
        matrix.append(dict(group=group, pkgbase=pkgbase, vendored=vendored,
                           upstream=upstream, msystem=msystem))

print('matrix=' + json.dumps(matrix, separators=(',', ':')))
