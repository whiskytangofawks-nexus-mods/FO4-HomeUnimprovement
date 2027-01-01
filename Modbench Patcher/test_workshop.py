from pathlib import Path
from typing import Any

import pytest

from patch import load
from workshop import (
    RADIO,
    RADIO_MENU,
    SCRAP_MENU,
    SCRAPPED_RADIOS,
    SWITCH,
    Config,
    Copy,
    Patched,
    World,
    plan,
)

BENCH, DECOR, QUEST, LOOSE_MOD = 'bench', 'decor', 'quest', 'loose_mod'
MOD, OURS = 'Mod.esp', 'HomeUnimprovement.esp'
STEEL, TOOLS = [{'Component': 'steel', 'Count': 2}], [{'Component': 'tools', 'Count': 1}]
OFF = {'Data': {'Function': 'GetGlobalValue', 'ParameterOneRecord': SWITCH}}
PERK = {'Flags': ['OR'], 'Data': {'Function': 'HasPerk', 'ParameterOneRecord': 'perk'}}
RULES = Config(plugin='Patch.esp', mod='Patch', built_later=(), keep_menus=frozenset({QUEST}), keep_recipes=frozenset({'trap'}), keep_plugins=('SBS',),
               keep_parts=('oil can',), parts={'c_Tools': ('saw', 'hammer')},
               yields={'cigarettes': {}, 'can': {}, 'plate': {'c_Steel': 1}, 'hot plate': {'c_Steel': 3, 'c_Tools': 1}, 'cigarettes crate': {'c_Steel': 4}})


def recipe(plugin: str = MOD, load_order: int = 1, editor_id: str = 'recipe', form_key: str = '000001:Mod.esp', **body: Any) -> Copy:
    return Copy(form_key, plugin, load_order, editor_id, '', {'WorkbenchKeyword': BENCH, 'CreatedObject': 'chair', 'Categories': [DECOR], 'Components': STEEL, **body})


def item(name: str, plugin: str = MOD, load_order: int = 1, form_key: str = 'item', **body: Any) -> Copy:
    return Copy(form_key, plugin, load_order, name, name, {'Components': STEEL, **body})


def patched(*recipes: Copy, junk: tuple[Copy, ...] = ()) -> Patched:
    return plan(World(recipes, junk, frozenset({BENCH}), frozenset({LOOSE_MOD}), {'c_Tools': 'tools', 'c_Steel': 'steel'},
                      {'chair': 'Chair', 'receiver': 'Old Radio', 'barrel': 'Radioactive Barrel'}, {'FormKey': SCRAPPED_RADIOS, 'Items': ['old']}), RULES)


def parts(*junk: Copy) -> list[Any]:
    return [held.body.get('Components') for held in patched(junk=junk).junk]


def test_another_mods_recipe_goes_behind_the_switch_with_its_own_conditions_kept() -> None:
    [switched] = patched(recipe(Conditions=[PERK])).switched
    first, second = switched.body['Conditions']
    assert first['Data']['ParameterOneRecord'] == SWITCH and 'Flags' not in first
    assert second == PERK


@pytest.mark.parametrize('stays', [
    recipe(Categories=[QUEST]), recipe(editor_id='trap'), recipe(form_key='000001:SBS - Farm.esp'),
    recipe(WorkbenchKeyword='chemistry'), recipe(CreatedObject=None), recipe(Conditions=[OFF])])
def test_a_recipe_stays_as_it_is(stays: Copy) -> None:
    assert patched(stays) == Patched((), (), (), (), None)


@pytest.mark.parametrize('menus', [None, []])
def test_a_recipe_with_no_menu_becomes_a_scrap_recipe(menus: list[str] | None) -> None:
    result = patched(recipe(Categories=menus))
    assert [held.body for held in result.hidden] == [{'CreatedObject': 'chair', 'Categories': [SCRAP_MENU], 'Components': STEEL}]
    assert not result.switched


def test_a_recipe_home_unimprovement_keeps_stays_when_another_mod_changes_it() -> None:
    assert not patched(recipe(OURS), recipe(MOD, 2)).switched


@pytest.mark.parametrize('ours', [recipe(OURS, Conditions=[OFF]), recipe(OURS, CreatedObject=None), recipe('HomeUnimprovement - Mod.esp', Conditions=[OFF])])
def test_a_recipe_another_mod_puts_back_goes_off_again(ours: Copy) -> None:
    assert [held.plugin for held in patched(ours, recipe(MOD, 2)).switched] == [MOD]


def test_a_radio_takes_a_radio_and_gives_one_back() -> None:
    result = patched(recipe(CreatedObject='receiver'))
    [radio] = result.radios
    assert (radio.body['Components'], radio.body['Categories']) == ([{'Component': RADIO, 'Count': 1}], [RADIO_MENU])
    assert result.scrapped_radios is not None and result.scrapped_radios['Items'] == ['old', 'receiver']


def test_a_radioactive_barrel_is_no_radio() -> None:
    assert not patched(recipe(CreatedObject='barrel')).radios


def test_junk_gives_what_home_unimprovements_item_of_the_same_name_gives() -> None:
    assert parts(item('Desk Fan', OURS, form_key='ours', Components=TOOLS), item('Desk Fan')) == [TOOLS]


def test_junk_that_is_a_part_gives_the_part() -> None:
    assert parts(item('Hand Saw')) == [TOOLS]


@pytest.mark.parametrize('name', ['Old Cigarettes', 'Tin Can'])
def test_junk_with_an_empty_yield_gives_nothing(name: str) -> None:
    assert parts(item(name)) == [None]


def test_junk_with_a_yield_of_its_own_gives_it() -> None:
    assert parts(item('Dinner Plate')) == [[{'Component': 'steel', 'Count': 1}]]


def test_the_longest_name_with_a_yield_wins() -> None:
    assert parts(item('Old Hot Plate')) == [[{'Component': 'steel', 'Count': 3}, {'Component': 'tools', 'Count': 1}]]


def test_the_longest_name_wins_whichever_list_holds_it() -> None:
    assert parts(item('Cigarettes Crate')) == [[{'Component': 'steel', 'Count': 4}]]


def test_junk_named_to_keep_its_parts_keeps_them() -> None:
    assert parts(item('Used Oil Can')) == []


def test_junk_that_already_gives_its_yield_stays_as_it_is() -> None:
    assert parts(item('Hot Plate', Components=[{'Component': 'tools', 'Count': 1}, {'Component': 'steel', 'Count': 3}])) == []


def test_junk_another_mod_changes_back_gives_the_part_again() -> None:
    assert parts(item('Fuse', OURS, form_key='fuse', Components=None), item('Fuse', MOD, 2, form_key='fuse')) == [None]


@pytest.mark.parametrize('left', [item('Seesaw'), item('Saw', Components=None), item('Saw', Keywords=[LOOSE_MOD])])
def test_other_items_stay_as_they_are(left: Copy) -> None:
    assert parts(left) == []


@pytest.mark.parametrize(('held', 'lacked'), [({'c_Steel': 'steel'}, 'c_Tools'), ({'c_Tools': 'tools'}, 'c_Steel')])
def test_a_component_the_load_order_lacks_is_refused(held: dict[str, str], lacked: str) -> None:
    world = World((), (), frozenset(), frozenset(), held, {}, {'Items': []})
    with pytest.raises(ValueError, match=lacked):
        plan(world, RULES)


def test_a_file_changes_the_data(tmp_path: Path) -> None:
    changes = tmp_path / 'changes.toml'
    changes.write_text('keep_plugins = ["Mine"]\n[patch]\nplugin = "Mine.esp"\n[parts]\nc_Radio = []\n[yields]\nanvil = { c_Steel = 9 }', encoding='utf-8')
    config = load(changes)
    assert (config.plugin, config.mod, config.keep_plugins) == ('Mine.esp', 'Home Unimprovement - Patch', ('Mine',))
    assert config.parts['c_Radio'] == () and config.parts['c_Tools']
    assert config.yields['anvil'] == {'c_Steel': 9} and config.yields['bottle'] == {} and config.yields['bucket']


@pytest.mark.parametrize('text', ['typo = 1', 'keep_menus = 1', 'keep_plugins = [1]', '[patch]\ntypo = 1', '[patch]\nplugin = 5',
                                  '[parts]\nc_Tools = "hammer"', '[parts]\nc_New = "hammer"',
                                  '[yields]\nanvil = 1', '[yields]\nanvil = { c_Steel = "9" }', '[yields]\nanvil = { c_Steel = 0 }'])
def test_a_change_the_patcher_cannot_use_is_refused(tmp_path: Path, text: str) -> None:
    changes = tmp_path / 'changes.toml'
    changes.write_text(text, encoding='utf-8')
    with pytest.raises(ValueError):
        load(changes)
