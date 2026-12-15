<!-- Français ou anglais, comme vous préférez. / French or English, as you prefer. -->

**Ce qui change / What changes**


**Vérifié / Checked**
- [ ] `python tests/run_all.py` (ou les tests liés au changement / or the tests related to the change)
- [ ] `ruff check opentoolbox packaging tests`
- [ ] nouveaux textes / new strings : `python packaging/i18n_catalog.py --update` puis/then `--check`
- [ ] nouvel outil / new tool : `python packaging/tool_list.py`
