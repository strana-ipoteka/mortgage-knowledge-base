"""Generate the public memo from the two private Google Sheets."""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from memo_formats import CellText, build_section, clean, norm, search_index

ROOT = Path(__file__).resolve().parents[1]
SOURCE = '1BIwMWMBAB7LR9MbR5qGrIXYbq_LdFshCPz1Q_l-Mqcs'
CONTROL = '14YwnO6gXtAm_mkWdV194QLJ51ajP3e9jC3L-1NQDR9s'
TABS = ['Разделы памятки', 'Банки и карточки', 'Условия по банкам', 'Строки таблиц']
BLOCKED = {'s16', 's17', 's19', 's21'}
PREFIX = 'window.MEMO_DATA='


class Sheet:
    def __init__(self, raw):
        grid = raw['data'][0]
        self.rows = [row.get('values', []) for row in grid.get('rowData', [])]
        while self.rows and not any(c.get('formattedValue') or c.get('note') for c in self.rows[-1]):
            self.rows.pop()
        self.last = len(self.rows)
        self.width = max((max((i for i,c in enumerate(row,1) if c.get('formattedValue') or c.get('note')), default=0) for row in self.rows), default=0)
        self.hidden_rows = {i for i,m in enumerate(grid.get('rowMetadata', []),1) if m.get('hiddenByUser')}
        self.hidden_cols = {i for i,m in enumerate(grid.get('columnMetadata', []),1) if m.get('hiddenByUser')}
        self.inherit = {}
        for merge in raw.get('merges', []):
            col = merge.get('startColumnIndex',0)+1
            if merge['endColumnIndex'] == col:
                first = merge.get('startRowIndex',0)+1
                for r in range(first+1,merge['endRowIndex']+1):
                    self.inherit[r,col] = first

    def cell(self, row, col, *, inherit=False):
        if inherit:
            row = self.inherit.get((row,col),row)
        values = self.rows[row-1] if 0 < row <= self.last else []
        c = values[col-1] if col <= len(values) else {}
        text = clean(c.get('formattedValue'))
        links = [c.get('hyperlink')] + [r.get('format',{}).get('link',{}).get('uri') for r in c.get('textFormatRuns', [])]
        for url in dict.fromkeys(links):
            if url and url.startswith(('http://','https://')) and url not in text:
                text = url if text.startswith(('extension://','chrome-extension://')) else '\n'.join(filter(None,[text,url]))
        return CellText(text, clean(c.get('note')))

    def visible_columns(self):
        return [c for c in range(1,self.width+1) if c not in self.hidden_cols]

    def visible_rows(self, first=1, last=None):
        return [r for r in range(first,(self.last if last is None else last)+1) if r not in self.hidden_rows]

    def values(self, row, columns=None, *, inherit=False):
        return [self.cell(row,c,inherit=inherit) for c in columns or self.visible_columns()]


def enabled(value):
    if value not in ('ДА','НЕТ'):
        raise ValueError('Неизвестная настройка видимости')
    return value == 'ДА'


def read_inputs(schema):
    from google.oauth2.service_account import Credentials
    from google.auth.transport.requests import AuthorizedSession
    creds = Credentials.from_service_account_info(json.loads(os.environ['GOOGLE_SHEETS_SERVICE_ACCOUNT_JSON']),
            scopes=['https://www.googleapis.com/auth/spreadsheets.readonly'])
    session = AuthorizedSession(creds)
    def get(sheet, endpoint='', **params):
        response = session.get('https://sheets.googleapis.com/v4/spreadsheets/'+sheet+endpoint,params=params,timeout=90)
        response.raise_for_status()
        return response.json()
    cfg = get(CONTROL,'/values:batchGet',ranges=["'"+name+"'!A:H" for name in TABS])
    controls = [block['values'] for block in cfg['valueRanges']]
    meta = get(SOURCE,fields='sheets(properties(sheetId,title))')
    titles = {s['properties']['sheetId']:s['properties']['title'] for s in meta['sheets']}
    active = {r[0] for r in controls[0][1:] if r and enabled(r[2])}
    result = {}
    for section in schema['secs']:
        if section['id'] not in active:
            continue
        title = titles[section['gid']].replace("'","''")
        fields = 'sheets(merges,data(rowMetadata(hiddenByUser),columnMetadata(hiddenByUser),rowData(values(formattedValue,note,hyperlink,textFormatRuns(format(link))))))'
        result[section['id']] = Sheet(get(SOURCE,ranges="'"+title+"'",fields=fields)['sheets'][0])
    return controls,result


def find_record(records, text, number, label):
    exact = [i for i,r in enumerate(records) if norm(label(r)) == norm(text)]
    if len(exact) == 1:
        return exact[0]
    index = int(number)-1
    if index in exact:
        return index
    raise ValueError('Правило видимости не удалось однозначно сопоставить: '+str(number))


def apply_rules(section, controls):
    sid = section['id']
    if section['kind'] == 'cards':
        items = section['items']
        cards = [i for i in items if i['t']=='card']
        hidden = set()
        for r in controls[1][1:]:
            if r and r[0]==sid and not enabled(r[4]):
                hidden.add(id(cards[find_record(cards,r[3],r[2],lambda c:c['n'])]))
        for r in controls[2][1:]:
            if not r or r[0]!=sid:
                continue
            override = r[7] if len(r)>7 else ''
            if enabled(r[6]) and not override:
                continue
            item = cards[find_record(cards,r[3],r[2],lambda c:c['n'])]
            if id(item) in hidden:
                continue
            label = r[4].split('·')[-1]
            blocks = [item['kv'], *item['more']]
            found = [(b,i) for b in blocks for i,e in enumerate(b) if e and norm(e[0])==norm(label)]
            if len(found)!=1:
                raise ValueError(f'{sid}: неоднозначное поле {r[5]}')
            block,i = found[0]
            if override:
                block[i] = [block[i][0],override,*block[i][2:]]
            if not enabled(r[6]):
                block[i] = None
        for item in cards:
            if 'kb' in item:
                item['kb'] = [v for e,v in zip(item['kv'],item['kb']) if e]
            item['kv'] = list(filter(None,item['kv']))
            item['more'] = [list(filter(None,b)) for b in item['more']]
            item['s'] = search_index(item)
        section['items'] = [i for i in items if id(i) not in hidden]
        section['n'] = len(cards)-len(hidden)
        section['banks'] = sorted({bank for i in section['items'] for bank in i.get('b',[])})
    elif section['kind']=='table':
        rows = section['rows']
        hidden = set()
        for r in controls[3][1:]:
            if r and r[0]==sid and not enabled(r[4]):
                hidden.add(find_record(rows,r[3],r[2],lambda row: next((v for v in row['c'] if v),'')))
        section['rows'] = [row for i,row in enumerate(rows) if i not in hidden]
        section['n'] = sum(not row.get('sub') and not row.get('span') for row in section['rows'])


def generate(schema,controls,sheets):
    for table,expected in zip(controls,['Показывать']*4):
        if not table or expected not in table[0] or len(table)<2:
            raise ValueError('Не удалось прочитать настройки')
    registry = {s['id']:s for s in schema['secs']}
    sections,seen = [],set()
    for r in controls[0][1:]:
        if not r: continue
        sid = r[0]
        if sid in seen: raise ValueError('Повтор ID '+sid)
        seen.add(sid)
        if not enabled(r[2]) or sid in BLOCKED: continue
        if sid not in registry: raise ValueError('Неизвестный формат раздела '+sid)
        s = dict(registry[sid])
        del s['gid']
        s.update(t=r[1],o=int(r[3]),g=int(r[4]))
        if not sheets[sid].last: raise ValueError('Пустой источник '+sid)
        build_section(s,sheets[sid])
        apply_rules(s,controls)
        if not (s.get('n') or s.get('programs')): raise ValueError('Пустой раздел '+sid)
        sections.append(s)
    if not registry.keys() <= seen or not sections:
        raise ValueError('Пропали строки настройки разделов')
    return {**schema,'secs':sorted(sections,key=lambda s:s['o']),'checks':[]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true')
    args=parser.parse_args()
    schema=json.loads((ROOT/'scripts/memo-schema.json').read_text())
    print('Начало проверки обеих таблиц (UTC):', datetime.now(timezone.utc).isoformat(timespec='seconds'))
    controls,sheets=read_inputs(schema)
    memo=generate(schema,controls,sheets)
    path=ROOT/'memo-data.js'
    previous=json.loads(path.read_text()[len(PREFIX):].strip().removesuffix(';'))
    old_sections = {section['id']: section for section in previous['secs']}
    for section in memo['secs']:
        sid = section['id']
        old = old_sections.get(sid, {})
        old_count = old.get('n', sum(len(p['rows']) for p in old.get('programs', [])))
        count = section.get('n', sum(len(p['rows']) for p in section.get('programs', [])))
        if old_count and count < old_count * 0.7:
            raise ValueError(f'{sid}: число записей сократилось с {old_count} до {count}')
        print(f'{sid}: {count} записей (было {old_count})')
    hidden = sorted(old_sections.keys() - {section['id'] for section in memo['secs']})
    print('Скрытые разделы:', ', '.join(hidden) or 'нет')
    # Publication time is metadata, so it must not trigger another deployment.
    previous.pop('updatedAt', None)
    changed = memo != previous
    print('Изменения:',changed,'Разделов:',len(memo['secs']))
    changed_sections = [
        section['id'] for section in memo['secs']
        if section != old_sections.get(section['id'])
    ]
    if changed_sections:
        print('Обновлённые разделы:', ', '.join(changed_sections))
    if not changed:
        print('Обе таблицы проверены. Данные на сайте не требуют обновления.')
    if changed and args.write:
        memo['updatedAt'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
        path.write_text(PREFIX+json.dumps(memo,ensure_ascii=False,separators=(',',':'))+';\n')


if __name__=='__main__':
    main()
