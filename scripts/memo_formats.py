"""Build public memo records from formatted Google Sheets grid data."""
import re

class CellText(str):
    def __new__(cls, text, note='', key=None):
        value = super().__new__(cls, text)
        value.note = note
        value.key = key
        return value

def take_note(value):
    if getattr(value, 'note', ''):
        return value.note
    return ''

def field(label, value):
    text = take_note(value)
    return (label, value, text) if text else (label, value)
removed = {'rnkb', 'severgaz', 'novokim', 'dvb', 'bfg', 'raif'}

aliases = {
    'sber': 'сбер,сбербанк', 'vtb': 'втб,банквтб',
    'dom': 'домрф,банкдомрф', 'alfa': 'альфа,альфабанк,банкальфа',
    'metall': 'металл,металлинвест,металлинвестбанк',
    'psb': 'псб,промсвязь,промсвязьбанк', 'absolut': 'абсолют,абсолютбанк',
    'bspb': 'бспб,банкспб,спб,санктпетербург,банксанктпетербург',
    'rshb': 'рсхб,россельхоз,россельхозбанк', 'rossiya': 'россия,банкроссия',
    'gpb': 'газпром,газпромбанк,гпб', 'tbank': 'тбанк,тинькофф',
    'sngb': 'снгб,сургутнефтегазбанк', 'levob': 'левобережный,банклевобережный',
    'novokim': 'новоким,новокимбанк', 'akcept': 'акцепт,банкакцепт',
    'tkb': 'ткб,транскапитал,транскапиталбанк', 'primorye': 'приморье,банкприморье,приморский',
    'akbars': 'акбарс,акбарсбанк', 'dvb': 'дальневосточный,двб,дальневосточныйбанк',
    'raif': 'райф,райффайзен,райффайзенбанк', 'bfg': 'бфж,банкбфж',
    'severgaz': 'севергаз,севергазбанк', 'mts': 'мтс,мтсбанк',
}
def clean(value):
    return str(value if value is not None else '').replace('\r\n', '\n').replace('\r', '\n').strip()


def norm(value):
    return re.sub(r'[^a-zа-я0-9]', '', clean(value).lower().replace('ё', 'е'))


alias_by_name = {'сбербанк': 'sber', 'втб': 'vtb', 'домрф': 'dom', 'альфабанк': 'alfa', 'металлинвестбанк': 'metall', 'промсвязьбанк': 'psb', 'абсолютбанк': 'absolut', 'уралсиб': 'uralsib', 'совкомбанк': 'sovcom', 'мкб': 'mkb', 'банксанктпетербург': 'bspb', 'россельхозбанк': 'rshb', 'вбрр': 'vbrr', 'банкроссия': 'rossiya', 'уралфд': 'uralfd', 'газпромбанк': 'gpb', 'атб': 'atb', 'мтс': 'mts', 'тбанк': 'tbank', 'снгб': 'sngb', 'убрир': 'ubrr', 'банклевобережный': 'levob', 'новокимбанк': 'novokim', 'банкакцепт': 'akcept', 'транскапиталбанк': 'tkb', 'примсоцбанк': 'primsoc', 'банкприморье': 'primorye', 'акбарс': 'akbars', 'дальневосточный': 'dvb', 'рнкб': 'rnkb', 'райффайзен': 'raif', 'новикомбанк': 'novikom'}
for bank, names in aliases.items():
    alias_by_name.update({name: bank for name in names.split(",")})

def bank_ids(name):
    # Multiple bank names share a row in the military mortgage sheet.
    if name.count(',') >= 4:
        return sorted({bid for part in name.split(',') for bid in bank_ids(part)})
    normalized = norm(name)
    if normalized in alias_by_name:
        return [alias_by_name[normalized]]
    matches = [alias for alias in alias_by_name if len(alias) >= 3 and normalized.startswith(alias)]
    return [alias_by_name[max(matches, key=len)]] if matches else []


def note(*parts, heading=False):
    result = {'t': 'note', 'x': '\n'.join(filter(None, parts))}
    notes = list(dict.fromkeys(filter(None, map(take_note, parts))))
    if notes:
        result['note'] = '\n\n'.join(notes)
    if heading:
        result['h'] = True
    return result


def card(name, fields, group='', more=(), banks=None, field_banks=None):
    tags = bank_ids(name) if banks is None else banks
    item = {'t': 'card', 'n': name, 'b': tags, 'g': group, 'kv': fields, 'more': list(more)}
    if text := take_note(name):
        item['note'] = text
    item['s'] = '\n'.join([name, group] + [text for pair in fields for text in pair] +
                           [text for block in more for pair in block for text in pair]).lower()
    if field_banks is not None:
        item['kb'] = field_banks
    return item


def fields(sheet, row, headers, columns=None):
    return [field(headers.get(col) or '', value) for col in (columns if columns is not None else headers)
            if (value := sheet.cell(row, col)) or value.note]


def named_cards(sheet, header, *, last=None, group='', names_are_banks=True, header_overrides=None):
    columns = [col for col in sheet.visible_columns() if col >= 2]
    headings = {col: sheet.cell(header, col) for col in columns}
    headings.update(header_overrides or {})
    for index in sheet.visible_rows(header + 1, last):
        name = sheet.cell(index, 1)
        body = fields(sheet, index, headings)
        if name and body:
            yield card(name, body, group, banks=None if names_are_banks else [])
        elif name or body:
            yield note(name, *(entry[1] for entry in body))


def row(data, sub=False, span=False):
    result = {'c': data, 'sub': sub}
    notes = {index: text for index, value in enumerate(data) if (text := take_note(value))}
    if notes:
        result['notes'] = notes
    if span:
        result['span'] = True
    return result


def build_subsidy_matrices(sheet):
    if (norm(sheet.cell(1, 1)) != 'банк'
            or not norm(sheet.cell(1, 2)).startswith('датаматрицы')
            or norm(sheet.cell(1, 3)) != 'ссылканаматрицу'):
        raise ValueError('Матрицы субсидирования: проверьте заголовки банка, даты и ссылки')
    columns = [col for col in sheet.visible_columns() if col >= 2]
    headings = {col: sheet.cell(1, col) or 'Дополнительная матрица' for col in columns}
    headings[2] = 'Дата начала действия матрицы'
    for index in sheet.visible_rows(2):
        name = sheet.cell(index, 1)
        if not name:
            continue
        entries = fields(sheet, index, headings, columns)
        if re.search(r'\bна\s+стопе\s*[.!]?    if sid in {'s0', 's1', 's2', 's4', 's5', 's6', 's16', 's17', 's20'}:
        header = {'s0': 2, 's2': 3, 's4': 2, 's6': 6, 's17': 4}.get(sid, 1)
        headline = [note(*(value for value in sheet.values(index) if value))
                    for index in sheet.visible_rows(1, header - 1)]
        if sid == 's0':
            # The first row names categories for the second-row labels.
            # The visible standalone warning in the last column applies across banks.
            headline = [note(sheet.cell(2, 25))] if sheet.cell(2, 25) else []
        elif sid == 's6':
            headline = [{**item, 'h': True} for item in headline]
        return [item for item in headline if item['x']] + list(named_cards(sheet, header))

    if sid in {'s7', 's14'}:
        grouped = [(2, 4)] if sid == 's7' else [(2, 6), (7, 7)]
        headings = {col: sheet.cell(1, col) for col in sheet.visible_columns() if col >= 2}
        result = []
        for start, end in grouped:
            more = [fields(sheet, index, headings) for index in sheet.visible_rows(start + 1, end)] if start < end else []
            result.append(card(sheet.cell(start, 1), fields(sheet, start, headings), more=tuple(filter(None, more))))
        if sid == 's7':
            result.append(note(sheet.cell(5, 1), heading=True))
        return result

    if sid == 's8':
        result = []
        for start, end in [(1, 18), (19, 38), (39, sheet.last)]:
            name = sheet.cell(start, 1)
            result.append(note(name, heading=True))
            result.extend(named_cards(sheet, start + 1, last=end, group=name, header_overrides={5: 'Срок кредита'}))
        return result

    if sid == 's15':
        result = []
        starts = [i for i in sheet.visible_rows() if i == 1 or not sheet.cell(i - 1, 1)]
        for start in starts:
            end = next((i for i in range(start + 1, sheet.last + 1) if not any(sheet.values(i))), sheet.last + 1)
            for col in range(1, sheet.width, 3):
                name = sheet.cell(start, col)
                if not name:
                    continue
                entries = []
                for index in range(start + 1, end):
                    label, rate = sheet.values(index, [col, col + 1])
                    if label or rate:
                        entries.append(field(f'ПВ от {label}' if re.fullmatch(r'[\d,.]+%', label) else label, rate))
                result.append(card(name, entries))
        return result

    if sid == 's18':
        result = [note(*sheet.values(1)), *named_cards(sheet, 2, last=30)]
        for start, end in [(38, 42), (43, 45)]:
            entries = []
            tags = []
            for index in range(start, end + 1):
                name, address = sheet.values(index, [3, 4])
                if name and address:
                    entries.append((name, address))
                    tags.append(bank_ids(name))
            banks = sorted({tag for group in tags for tag in group})
            result.append(card(sheet.cell(start, 1), [('Инструкция', sheet.cell(start, 2)), *entries],
                               banks=banks, field_banks=[banks, *tags]))
        result.append(note(*sheet.values(56)))
        result.append(card(sheet.cell(81, 1), [('Расходы', sheet.cell(81, 2))]))
        return result

    raise ValueError(sid)


def build_table(sid, sheet):
    if sid == 's3':
        columns = sheet.visible_columns()
        result = []
        for index in sheet.visible_rows():
            values = sheet.values(index, columns, inherit=True)
            if any(values):
                if index > 9:
                    result.append(row([values[0]], span=True))
                else:
                    result.append(row(values))
        return [], result, 0, None

    columns = sheet.visible_columns()
    kv_start = next(col for col in columns if '(КВ)' in sheet.cell(1, col))
    if sid in {'s10', 's11'}:
        columns = [col for col in columns if col < 4 or col >= kv_start]
    label_count = next(col for col in range(1, sheet.width + 1) if norm(sheet.cell(1, col)) == 'банк') - 1
    head = [f'КВ · {sheet.cell(2, col)}' if col >= kv_start else sheet.cell(2, col) for col in columns]
    result = []
    for index in sheet.visible_rows(3):
        values = sheet.values(index, columns)
        if not any(values):
            continue
        if sid == 's9' and index == 5:
            result.append(row([next(value for value in values if value)], span=True))
        elif sid in {'s10', 's11'} and index == 3:
            result.append(row([sheet.cell(index, kv_start)], span=True))
        else:
            if index >= 5:
                values = sheet.values(index, columns, inherit=True)
            result.append(row(values))
    bank_columns = [bank_ids(sheet.cell(2, col)) if col > label_count else [] for col in columns]
    return head, result, label_count, bank_columns


def prune_card(item):
    if item['t'] != 'card':
        return item
    recent = [bank for bank in item['b'] if bank not in removed]
    if item['b'] and not recent:
        return None
    if len(recent) != len(item['b']):
        assert not item.get('kb'), item['n']
        name = re.sub(r',\s*Новокимбанк\s*\([^)]*\)', '', item['n'], flags=re.I)
        assert name != item['n'], item['n']
        item['n'], item['b'] = name, recent
    return item


def search_index(item):
    return '\n'.join([item['n'], item['g']]
                     + [text for entry in item['kv'] for text in entry]
                     + [text for block in item['more'] for entry in block for text in entry]).lower()


def build_section(section, sheet):
    sid = section["id"]
    if sid == "s13":
        return build_loyalty(section, sheet)
    if section['kind'] == 'cards':
        items = [item for raw in build_cards(sid, sheet) if (item := prune_card(raw)) is not None]
        if sid == 's6':
            items = [item for item in items if
                     (item['x'].strip() != 'Нет' if item['t'] == 'note' else len(item['b']) <= 1)]
        if sid == 's0':
            # The banner requested for removal was sourced from Y2.
            items = [i for i in items if i['t'] != 'note' or i['x'] != sheet.cell(2, 25)]
        for item in items:
            if item['t'] != 'card':
                continue
            if sid == 's2':
                item['kv'] = [entry for entry in item['kv'] if entry[0] != 'Ставка']
            item['s'] = search_index(item)
        section['items'] = items
        if sid == 's4':
            section.pop('notes', None)
            header = sheet.cell(2, 6)
            if text := take_note(header):
                section['notes'] = [[header, text]]
        section['banks'] = sorted({bid for item in items for bid in item.get('b', [])})
        section['n'] = sum(item['t'] == 'card' for item in items)
    else:
        section['head'], section['rows'], section['lab'], section['bc'] = build_table(sid, sheet)
        if sid == 's9':
            section.pop('headerNotes', None)
            notes = {pos: text for pos, col in enumerate(sheet.visible_columns()) if (text := take_note(sheet.cell(2, col)))}
            if notes:
                section['headerNotes'] = notes
        section['banks'] = sorted({bid for col in section['bc'] or [] for bid in col})
        assert not removed.intersection(section['banks']), sid
        section['n'] = sum(not item['sub'] and not item.get('span', False) for item in section['rows'])
    return section


def build_loyalty(section, sheet):
    starts = [r for r in range(2, sheet.last + 1) if sheet.cell(r, 1) and sheet.cell(r, 3)
              and '%' in sheet.cell(r, 4)]
    if len(starts) != 3:
        raise ValueError('Сбер ПЛ: изменилась структура программ')
    programs = []
    for start, columns, term_col, hidden in zip(starts, [[4,8,9,10], [4,8,9,10,11], [4,5,6,8,9,10,11]], [6,6,7], [False,True,False]):
        rows = []
        for r in range(start, sheet.last + 1):
            if '%' not in sheet.cell(r, 4):
                break
            rows.append([sheet.cell(r, c, inherit=True) for c in columns])
        program = dict(name=' '.join(sheet.cell(start, 3).split()), bank=sheet.cell(start, 1),
                       downPayment=sheet.cell(start, 2), term=sheet.cell(start, term_col),
                       head=[[' '.join(sheet.cell(start-1,c).split()).replace('уровня уровня','уровней'),
                              sheet.cell(start-1,c).note] for c in columns], rows=rows)
        if hidden:
            program['hidden'] = True
        programs.append(program)
    section.update(banks=['sber'], programs=programs, info=[
        dict(title=sheet.cell(1,12), text=sheet.cell(2,12), immediate=True),
        dict(title='Застройщики на программе лояльности', text=sheet.cell(2,13))])
    return section
, name, flags=re.I):
            item = card(name, [('Статус субсидирования', 'На стопе'), *entries])
            item['matrixPaused'] = True
            yield item
        elif entries:
            yield card(name, entries)


def build_cards(sid, sheet):
    if sid == 's12':
        return list(build_subsidy_matrices(sheet))
    if sid in {'s0', 's1', 's2', 's4', 's5', 's6', 's12', 's16', 's17', 's20'}:
        header = {'s0': 2, 's2': 3, 's4': 2, 's6': 6, 's17': 4}.get(sid, 1)
        headline = [note(*(value for value in sheet.values(index) if value))
                    for index in sheet.visible_rows(1, header - 1)]
        if sid == 's0':
            # The first row names categories for the second-row labels.
            # The visible standalone warning in the last column applies across banks.
            headline = [note(sheet.cell(2, 25))] if sheet.cell(2, 25) else []
        elif sid == 's6':
            headline = [{**item, 'h': True} for item in headline]
        override = {4: 'Дополнительная матрица'} if sid == 's12' else {}
        return [item for item in headline if item['x']] + list(named_cards(sheet, header, header_overrides=override))

    if sid in {'s7', 's14'}:
        grouped = [(2, 4)] if sid == 's7' else [(2, 6), (7, 7)]
        headings = {col: sheet.cell(1, col) for col in sheet.visible_columns() if col >= 2}
        result = []
        for start, end in grouped:
            more = [fields(sheet, index, headings) for index in sheet.visible_rows(start + 1, end)] if start < end else []
            result.append(card(sheet.cell(start, 1), fields(sheet, start, headings), more=tuple(filter(None, more))))
        if sid == 's7':
            result.append(note(sheet.cell(5, 1), heading=True))
        return result

    if sid == 's8':
        result = []
        for start, end in [(1, 18), (19, 38), (39, sheet.last)]:
            name = sheet.cell(start, 1)
            result.append(note(name, heading=True))
            result.extend(named_cards(sheet, start + 1, last=end, group=name, header_overrides={5: 'Срок кредита'}))
        return result

    if sid == 's15':
        result = []
        starts = [i for i in sheet.visible_rows() if i == 1 or not sheet.cell(i - 1, 1)]
        for start in starts:
            end = next((i for i in range(start + 1, sheet.last + 1) if not any(sheet.values(i))), sheet.last + 1)
            for col in range(1, sheet.width, 3):
                name = sheet.cell(start, col)
                if not name:
                    continue
                entries = []
                for index in range(start + 1, end):
                    label, rate = sheet.values(index, [col, col + 1])
                    if label or rate:
                        entries.append(field(f'ПВ от {label}' if re.fullmatch(r'[\d,.]+%', label) else label, rate))
                result.append(card(name, entries))
        return result

    if sid == 's18':
        result = [note(*sheet.values(1)), *named_cards(sheet, 2, last=30)]
        for start, end in [(38, 42), (43, 45)]:
            entries = []
            tags = []
            for index in range(start, end + 1):
                name, address = sheet.values(index, [3, 4])
                if name and address:
                    entries.append((name, address))
                    tags.append(bank_ids(name))
            banks = sorted({tag for group in tags for tag in group})
            result.append(card(sheet.cell(start, 1), [('Инструкция', sheet.cell(start, 2)), *entries],
                               banks=banks, field_banks=[banks, *tags]))
        result.append(note(*sheet.values(56)))
        result.append(card(sheet.cell(81, 1), [('Расходы', sheet.cell(81, 2))]))
        return result

    raise ValueError(sid)


def build_table(sid, sheet):
    if sid == 's3':
        columns = sheet.visible_columns()
        result = []
        for index in sheet.visible_rows():
            values = sheet.values(index, columns, inherit=True)
            if any(values):
                if index > 9:
                    result.append(row([values[0]], span=True))
                else:
                    result.append(row(values))
        return [], result, 0, None

    columns = sheet.visible_columns()
    kv_start = next(col for col in columns if '(КВ)' in sheet.cell(1, col))
    if sid in {'s10', 's11'}:
        columns = [col for col in columns if col < 4 or col >= kv_start]
    label_count = next(col for col in range(1, sheet.width + 1) if norm(sheet.cell(1, col)) == 'банк') - 1
    head = [f'КВ · {sheet.cell(2, col)}' if col >= kv_start else sheet.cell(2, col) for col in columns]
    result = []
    for index in sheet.visible_rows(3):
        values = sheet.values(index, columns)
        if not any(values):
            continue
        if sid == 's9' and index == 5:
            result.append(row([next(value for value in values if value)], span=True))
        elif sid in {'s10', 's11'} and index == 3:
            result.append(row([sheet.cell(index, kv_start)], span=True))
        else:
            if index >= 5:
                values = sheet.values(index, columns, inherit=True)
            result.append(row(values))
    bank_columns = [bank_ids(sheet.cell(2, col)) if col > label_count else [] for col in columns]
    return head, result, label_count, bank_columns


def prune_card(item):
    if item['t'] != 'card':
        return item
    recent = [bank for bank in item['b'] if bank not in removed]
    if item['b'] and not recent:
        return None
    if len(recent) != len(item['b']):
        assert not item.get('kb'), item['n']
        name = re.sub(r',\s*Новокимбанк\s*\([^)]*\)', '', item['n'], flags=re.I)
        assert name != item['n'], item['n']
        item['n'], item['b'] = name, recent
    return item


def search_index(item):
    return '\n'.join([item['n'], item['g']]
                     + [text for entry in item['kv'] for text in entry]
                     + [text for block in item['more'] for entry in block for text in entry]).lower()


def build_section(section, sheet):
    sid = section["id"]
    if sid == "s13":
        return build_loyalty(section, sheet)
    if section['kind'] == 'cards':
        items = [item for raw in build_cards(sid, sheet) if (item := prune_card(raw)) is not None]
        if sid == 's6':
            items = [item for item in items if
                     (item['x'].strip() != 'Нет' if item['t'] == 'note' else len(item['b']) <= 1)]
        if sid == 's0':
            # The banner requested for removal was sourced from Y2.
            items = [i for i in items if i['t'] != 'note' or i['x'] != sheet.cell(2, 25)]
        for item in items:
            if item['t'] != 'card':
                continue
            if sid == 's2':
                item['kv'] = [entry for entry in item['kv'] if entry[0] != 'Ставка']
            item['s'] = search_index(item)
        section['items'] = items
        if sid == 's4':
            section.pop('notes', None)
            header = sheet.cell(2, 6)
            if text := take_note(header):
                section['notes'] = [[header, text]]
        section['banks'] = sorted({bid for item in items for bid in item.get('b', [])})
        section['n'] = sum(item['t'] == 'card' for item in items)
    else:
        section['head'], section['rows'], section['lab'], section['bc'] = build_table(sid, sheet)
        if sid == 's9':
            section.pop('headerNotes', None)
            notes = {pos: text for pos, col in enumerate(sheet.visible_columns()) if (text := take_note(sheet.cell(2, col)))}
            if notes:
                section['headerNotes'] = notes
        section['banks'] = sorted({bid for col in section['bc'] or [] for bid in col})
        assert not removed.intersection(section['banks']), sid
        section['n'] = sum(not item['sub'] and not item.get('span', False) for item in section['rows'])
    return section


def build_loyalty(section, sheet):
    starts = [r for r in range(2, sheet.last + 1) if sheet.cell(r, 1) and sheet.cell(r, 3)
              and '%' in sheet.cell(r, 4)]
    if len(starts) != 3:
        raise ValueError('Сбер ПЛ: изменилась структура программ')
    programs = []
    for start, columns, term_col, hidden in zip(starts, [[4,8,9,10], [4,8,9,10,11], [4,5,6,8,9,10,11]], [6,6,7], [False,True,False]):
        rows = []
        for r in range(start, sheet.last + 1):
            if '%' not in sheet.cell(r, 4):
                break
            rows.append([sheet.cell(r, c, inherit=True) for c in columns])
        program = dict(name=' '.join(sheet.cell(start, 3).split()), bank=sheet.cell(start, 1),
                       downPayment=sheet.cell(start, 2), term=sheet.cell(start, term_col),
                       head=[[' '.join(sheet.cell(start-1,c).split()).replace('уровня уровня','уровней'),
                              sheet.cell(start-1,c).note] for c in columns], rows=rows)
        if hidden:
            program['hidden'] = True
        programs.append(program)
    section.update(banks=['sber'], programs=programs, info=[
        dict(title=sheet.cell(1,12), text=sheet.cell(2,12), immediate=True),
        dict(title='Застройщики на программе лояльности', text=sheet.cell(2,13))])
    return section
