"""Makes the patch that holds every mod in the load order to Home Unimprovement's build menu. Argument: a file of changes to homeunimprovement.toml, if any."""
import json
import logging
import sys
import tomllib
from collections.abc import Collection, Iterable
from pathlib import Path
from typing import Any

import medit

from workshop import (
    CREATED_OBJECT,
    HOME_UNIMPROVEMENT,
    SCRAPPED_RADIOS,
    Config,
    Copy,
    Patched,
    World,
    plan,
)

DEFAULTS = Path(__file__).with_name('homeunimprovement.toml')
REPORT = 'report.txt'
BENCHES = 'WorkshopWorkbenchType'
LOOSE_MOD = 'ObjectTypeLooseMod'
BATCH = 1000

log = logging.getLogger('homeunimprovement')


def _is_names(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(name, str) for name in value)


def _is_yield(value: object) -> bool:
    return isinstance(value, dict) and all(type(count) is int and count > 0 for count in value.values())


def _fits(shipped: object, value: object) -> bool:
    return _is_names(value) if isinstance(shipped, list) else type(value) is type(shipped)


def _changed(name: str, shipped: Any, value: Any) -> Any:
    if not _fits(shipped, value):
        raise ValueError(f'{name} cannot be {value!r}.')
    if not isinstance(shipped, dict):
        return value
    if name == 'patch' and (unknown := value.keys() - shipped.keys()):
        raise ValueError(f'The patcher has no {name}.{", ".join(sorted(unknown))} to change.')
    for key, held in value.items():
        if not (_is_yield(held) if name == 'yields' else _fits(shipped.get(key, []), held)):
            raise ValueError(f'{name}.{key} cannot be {held!r}.')
    return shipped | value


def load(changes: Path | None = None) -> Config:
    """The patcher's own data, with the changes a file makes to it."""
    data = tomllib.loads(DEFAULTS.read_text(encoding='utf-8'))
    changed = tomllib.loads(changes.read_text(encoding='utf-8')) if changes is not None else {}
    if unknown := changed.keys() - data.keys():
        raise ValueError(f'The patcher has no {", ".join(sorted(unknown))} to change.')
    data |= {name: _changed(name, data[name], value) for name, value in changed.items()}
    return Config(plugin=data['patch']['plugin'], mod=data['patch']['mod'], built_later=tuple(data['patch']['built_later']),
                  keep_menus=frozenset(data['keep_menus']), keep_recipes=frozenset(data['keep_recipes']), keep_plugins=tuple(data['keep_plugins']),
                  keep_parts=tuple(data['keep_parts']), parts={component: tuple(words) for component, words in data['parts'].items()},
                  yields={word: {} for word in data['no_parts']} | data['yields'])


def _listed(texts: Iterable[str]) -> str:
    return ', '.join("'" + text.replace("'", "''") + "'" for text in texts)


def _copies(record_type: str, without: Collection[str]) -> tuple[Copy, ...]:
    return tuple(Copy(row['form_key'], row['plugin'], row['load_order_idx'], row['editor_id'] or '', row['full_name'] or '', json.loads(row['body']))
                 for row in medit.select(f"SELECT form_key, plugin, load_order_idx, editor_id, full_name, body FROM records "
                                         f"WHERE is_active AND plugin NOT IN ({_listed(without)}) AND record_type = '{record_type}'"))


def _form_keys(record_type: str) -> dict[str, str]:
    """The FormKey of each record of a type, by EditorID."""
    return {row['editor_id']: row['form_key'] for row in medit.select(
        f"SELECT form_key, editor_id FROM records WHERE is_active AND is_winner AND record_type = '{record_type}' AND editor_id IS NOT NULL")}


def _full_names(form_keys: Collection[str]) -> dict[str, str]:
    ordered = sorted(form_keys)
    return {row['form_key']: row['full_name'] or '' for start in range(0, len(ordered), BATCH) for row in medit.select(
        f'SELECT form_key, full_name FROM records WHERE is_active AND is_winner AND form_key IN ({_listed(ordered[start:start + BATCH])})')}


def fetch(without: Collection[str]) -> World:
    """Reads the active load order without the plugins named."""
    recipes = _copies('cobj', without)
    lists = [held for held in _copies('flst', without) if held.form_key == SCRAPPED_RADIOS]
    if not any(held.plugin == HOME_UNIMPROVEMENT for held in recipes):
        raise ValueError(f'{HOME_UNIMPROVEMENT} is not in the active load order.')
    keywords = _form_keys('kywd')
    return World(recipes, _copies('misc', without), frozenset(form_key for name, form_key in keywords.items() if name.startswith(BENCHES)),
                 frozenset(form_key for name, form_key in keywords.items() if name == LOOSE_MOD), _form_keys('cmpo'),
                 _full_names({held.body[CREATED_OBJECT] for held in recipes if held.body.get(CREATED_OBJECT)}),
                 max(lists, key=lambda held: held.load_order).body)


def report(patched: Patched) -> list[str]:
    def rows(held: Iterable[Copy]) -> list[str]:
        return sorted(f'{copy.editor_id}\t{copy.plugin}' for copy in held)
    return ['# The recipes that go behind the switch', *rows(patched.switched), '', '# The radios', *rows(patched.radios),
            '', '# The recipes that only scrapping uses', *rows(patched.hidden),
            '', '# The junk whose parts change', *rows(patched.junk)]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    changes = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    config = load(changes)
    patched = plan(fetch((config.plugin, *config.built_later)), config)
    records = [held.body for held in (*patched.switched, *patched.radios, *patched.hidden, *patched.junk)]
    if patched.scrapped_radios is not None:
        records.append(patched.scrapped_radios)
    plugin = medit.make_patch_plugin(config.plugin, config.mod, records, flags=['Small'], replace=True)
    for diagnostic in plugin.diagnostics:
        log.warning('%s: %s', diagnostic.form_key, diagnostic.message)
    if changes is not None:
        changes.with_name(REPORT).write_text('\n'.join(report(patched)) + '\n', encoding='utf-8')
    log.info('%d recipes off the menu, %d radios, %d junk items', len(patched.switched) + len(patched.hidden), len(patched.radios), len(patched.junk))


if __name__ == '__main__':
    main()
