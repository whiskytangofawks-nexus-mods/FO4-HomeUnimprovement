"""The rules of the build menu: which recipes stay on it, what a radio takes, and what junk gives."""
import re
from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass

from medit import JsonRecord

# A record's body, a JsonRecord, is Mutagen's JSON, its shape unverified here: a field every record of its type holds is indexed, so its absence fails
# loudly, and any other is read with get and its default.

HOME_UNIMPROVEMENT = 'HomeUnimprovement.esp'
OWN_PATCHES = 'HomeUnimprovement - '
SWITCH = f'000800:{HOME_UNIMPROVEMENT}'
RADIO = f'000024:{HOME_UNIMPROVEMENT}'
RADIO_MENU = '16AC69:Fallout4.esm'
SCRAP_MENU = '106D8F:Fallout4.esm'
SCRAPPED_RADIOS = '2462E3:Fallout4.esm'
RADIO_WORD = 'radio'
WORKBENCH = 'WorkbenchKeyword'
CREATED_OBJECT = 'CreatedObject'
CATEGORIES = 'Categories'
CONDITIONS = 'Conditions'
COMPONENTS = 'Components'
KEYWORDS = 'Keywords'
ITEMS = 'Items'


@dataclass(frozen=True)
class Copy:
    """One plugin's copy of a record."""
    form_key: str
    plugin: str
    load_order: int
    editor_id: str
    name: str
    body: JsonRecord


@dataclass(frozen=True)
class Config:
    plugin: str
    mod: str
    built_later: tuple[str, ...]
    keep_menus: frozenset[str]
    keep_recipes: frozenset[str]
    keep_plugins: tuple[str, ...]
    keep_parts: tuple[str, ...]
    parts: Mapping[str, tuple[str, ...]]
    yields: Mapping[str, Mapping[str, int]]


@dataclass(frozen=True)
class World:
    """Every copy of each recipe and miscellaneous item, and what the rules look up by name."""
    recipes: tuple[Copy, ...]
    junk: tuple[Copy, ...]
    benches: frozenset[str]
    loose_mods: frozenset[str]
    components: Mapping[str, str]
    made_names: Mapping[str, str]
    scrapped_radios: JsonRecord


@dataclass(frozen=True)
class Patched:
    switched: tuple[Copy, ...]
    radios: tuple[Copy, ...]
    hidden: tuple[Copy, ...]
    junk: tuple[Copy, ...]
    scrapped_radios: JsonRecord | None


@dataclass(frozen=True)
class _Record:
    """A record's winning copy, and the one Home Unimprovement gives it, if any."""
    winner: Copy
    ours: Copy | None


def _records(copies: Collection[Copy]) -> Iterator[_Record]:
    ordered = sorted(copies, key=lambda held: held.load_order)
    winners = {held.form_key: held for held in ordered}
    ours = {held.form_key: held for held in ordered if held.plugin == HOME_UNIMPROVEMENT or held.plugin.startswith(OWN_PATCHES)}
    return (_Record(held, ours.get(form_key)) for form_key, held in sorted(winners.items()))


def _changed(held: Copy, **fields: object) -> Copy:
    return Copy(held.form_key, held.plugin, held.load_order, held.editor_id, held.name, held.body | fields)


def _named(text: str, words: Collection[str]) -> list[str]:
    return [word for word in words if re.search(rf'\b{re.escape(word)}\b', text, re.IGNORECASE)]


def _is_off(recipe: Copy) -> bool:
    return not recipe.body.get(CREATED_OBJECT) or any(
        condition['Data'].get('ParameterOneRecord') == SWITCH for condition in recipe.body.get(CONDITIONS) or [])


def _switched(recipe: Copy) -> Copy:
    switch = {'MutagenObjectType': 'ConditionFloat', 'ComparisonValue': 1.0,
              'Data': {'MutagenObjectType': 'FunctionConditionData', 'Function': 'GetGlobalValue', 'ParameterOneRecord': SWITCH}}
    # First, because a condition after one flagged OR joins its group.
    return _changed(recipe, **{CONDITIONS: [switch, *(recipe.body.get(CONDITIONS) or [])]})


def _stays(recipe: Copy, config: Config) -> bool:
    menus = recipe.body.get(CATEGORIES) or []
    origin = recipe.form_key.partition(':')[2]
    return not config.keep_menus.isdisjoint(menus) or recipe.editor_id in config.keep_recipes or origin.startswith(config.keep_plugins)


def _plan_recipes(world: World, config: Config) -> tuple[list[Copy], list[Copy], list[Copy]]:
    switched, radios, hidden = [], [], []
    for record in _records(world.recipes):
        recipe = record.winner
        if recipe.body.get(WORKBENCH) not in world.benches or _is_off(recipe):
            continue
        if record.ours is not None:
            if _is_off(record.ours):
                switched.append(_switched(recipe))
        elif _stays(recipe, config):
            continue
        elif not recipe.body.get(CATEGORIES):
            # The game lists a workshop recipe with no menu under Miscellaneous. A scrap recipe needs no workbench.
            scrap = _changed(recipe, **{CATEGORIES: [SCRAP_MENU]})
            del scrap.body[WORKBENCH]
            hidden.append(scrap)
        elif _named(world.made_names.get(recipe.body[CREATED_OBJECT], ''), [RADIO_WORD]):
            radios.append(_changed(recipe, **{COMPONENTS: [_component(RADIO)], CATEGORIES: [RADIO_MENU]}))
        else:
            switched.append(_switched(recipe))
    return switched, radios, hidden


def _component(form_key: str, count: int = 1) -> JsonRecord:
    return {'Component': form_key, 'Count': count}


def _counts(components: list[JsonRecord] | None) -> dict[str, int]:
    return {held['Component']: held['Count'] for held in components or []}


def _parts(item: Copy, by_name: Mapping[str, list[JsonRecord] | None], world: World, config: Config) -> list[JsonRecord] | None:
    """The components an item of another mod gives."""
    if item.name in by_name:
        return by_name[item.name]
    if words := _named(item.name, (*config.yields, *config.keep_parts)):
        word = max(words, key=len)
        if word in config.keep_parts:
            return item.body[COMPONENTS]
        return [_component(world.components[component], count) for component, count in config.yields[word].items()] or None
    component = next((component for component, words in config.parts.items() if _named(item.name, words)), None)
    return item.body[COMPONENTS] if component is None else [_component(world.components[component])]


def _plan_junk(world: World, config: Config) -> Iterator[Copy]:
    records = list(_records(world.junk))
    by_name = {record.ours.name: record.ours.body.get(COMPONENTS) for record in records if record.ours is not None and record.ours.name}
    for record in records:
        item = record.winner
        held = item.body.get(COMPONENTS)
        if record.ours is not None:
            parts = record.ours.body.get(COMPONENTS)
        elif held and world.loose_mods.isdisjoint(item.body.get(KEYWORDS) or []):
            parts = _parts(item, by_name, world, config)
        else:
            continue
        if _counts(parts) != _counts(held):
            changed = _changed(item, **{COMPONENTS: parts})
            if not parts:
                del changed.body[COMPONENTS]
            yield changed


def plan(world: World, config: Config) -> Patched:
    if unknown := {*config.parts, *(component for gives in config.yields.values() for component in gives)} - world.components.keys():
        raise ValueError(f'The load order has no component {", ".join(sorted(unknown))}.')
    switched, radios, hidden = _plan_recipes(world, config)
    scrapped = world.scrapped_radios[ITEMS]
    added = [made for made in dict.fromkeys(radio.body[CREATED_OBJECT] for radio in radios) if made not in scrapped]
    return Patched(tuple(switched), tuple(radios), tuple(hidden), tuple(_plan_junk(world, config)),
                   world.scrapped_radios | {ITEMS: [*scrapped, *added]} if added else None)
