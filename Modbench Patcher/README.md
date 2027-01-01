# Home Unimprovement's Modbench patcher

Makes a patch that holds the other mods in your load order to Home Unimprovement's build menu:

- Their build recipes go off the menu, and come back with the switch in Home Unimprovement's settings. Quest recipes, what scrapping gives, wires and Settler Built Settlements' plans stay.
- A radio takes one radio to build, and gives one when scrapped.
- Junk that is a part gives the part: a hammer gives tools, and a desk fan a motor.
- Junk gives materials only where it holds a usable amount: a can gives nothing, and a bucket gives steel.

It needs [Home Unimprovement](https://www.nexusmods.com/fallout4/mods/76837) and [Modbench](https://www.nexusmods.com/skyrimspecialedition/mods/204847).

1. Unzip this folder anywhere outside the game and your mods.
2. In Modbench, create an empty mod named `Home Unimprovement - Patch`, and enable it.
3. Run this in a Modbench terminal, with `python` in place of `python3` on Windows:

   ```sh
   python3 "<the folder>/patch.py"
   ```

4. Enable `Home Unimprovement - Patch.esp`, load it after the mods that add build recipes and junk, and deploy.

Run it again each time those mods change.

To change the rules, write a file of your own changes to [homeunimprovement.toml](homeunimprovement.toml), and name it after `patch.py`. The run then also writes `report.txt` beside your file: every recipe and piece of junk that it changes.
