"""Explicit deterministic transformations only. No fallback to a remote model."""
import json
import re


_CSS_LEXEME = re.compile(
    r"/\*[\s\S]*?\*/|\"(?:\\[\s\S]|[^\"\\])*\"|"
    r"'(?:\\[\s\S]|[^'\\])*'|\\[\s\S]|[(){}\[\];]"
)
_CSS_SPACE = r'(?:\s|/\*[\s\S]*?\*/)*'


def _constant(value):
    raise ValueError(f'Недопустимая константа JSON: {value}')


def _load(text):
    def unique(items):
        if len(dict(items))!=len(items):raise ValueError('Повтор ключа JSON')
        return dict(items)
    return json.loads(text, parse_constant=_constant,object_pairs_hook=unique)


def _replace_field(text, key, value):
    data = _load(text.removeprefix("\ufeff"))
    if not isinstance(data, dict) or key not in data:
        raise ValueError(f'Поле верхнего уровня отсутствует: {key!r}')
    data[key] = value
    prefix="\ufeff" if text.startswith("\ufeff") else ""
    newline="\r\n" if "\r\n" in text else "\n"
    indent=re.search(r'\n([ \t]+)"',text)
    output=json.dumps(data,ensure_ascii=False,allow_nan=False,indent=indent[1] if indent else None)
    return prefix+output.replace("\n",newline)+(newline if text.endswith("\n") else "")


def _replace_css(text, declaration, value):
    start = depth = 0
    span = None
    for token in _CSS_LEXEME.finditer(text + ';'):
        symbol = token[0]
        if symbol in ('(', '['):
            depth += 1
        elif symbol in (')', ']'):
            depth -= 1
        elif depth == 0 and symbol in ('{', '}', ';'):
            if symbol != '{':
                match = declaration.fullmatch(text, start, token.start())
                if match:
                    if span is not None:
                        raise ValueError('Найдено несколько подходящих деклараций CSS')
                    span = match.span(1)
            start = token.end()
    if span is None:
        raise ValueError('Подходящая декларация CSS отсутствует')
    left, right = span
    return text[:left] + value + text[right:]


def apply(goal: str, texts: dict[int, str]) -> dict[int, str] | None:

    for prefix, size in (('JSON поле ', 2), ('CSS значение ', 3), ('Переименовать ', 2)):
        if goal.startswith(prefix):
            args = _load(goal[len(prefix):])
            command = prefix
            break
    else:
        return None
    if not isinstance(args, list) or len(args) != size:
        raise ValueError('Неверное число аргументов команды')
    if command == 'JSON поле ':
        key, value = args
        if not isinstance(key, str):
            raise ValueError('Имя поля JSON должно быть строкой')
        return {i: _replace_field(text, key, value) for i, text in texts.items()}
    if not all(isinstance(arg, str) for arg in args):
        raise ValueError('Аргументы команды должны быть строками')
    if command == 'CSS значение ':
        prop, old, new = args
        if not re.fullmatch(r'(?:--[\w-]+|-?[a-zA-Z_][\w-]*)', prop):
            raise ValueError('Неверное имя свойства CSS')
        if not new.strip() or any(ch in new for ch in '{};'):raise ValueError('Ожидается одно значение CSS')
        name = re.escape(prop)
        if not prop.startswith('--'):
            name = f'(?ai:{name})'
        declaration = re.compile(
            f'{_CSS_SPACE}{name}{_CSS_SPACE}:{_CSS_SPACE}'
            f'({re.escape(old.strip())}){_CSS_SPACE}'
        )
        return {i: _replace_css(text, declaration, new) for i, text in texts.items()}
    old, new = args
    if not old.isidentifier() or not new.isidentifier():
        raise ValueError('Ожидались два идентификатора')
    pattern = re.compile(rf'(?<!\w){re.escape(old)}(?!\w)')
    return {i: pattern.sub(new, text) for i, text in texts.items()}


COMMANDS={"Заменить точно":"replace","Replace exactly":"replace","JSON поле":"JSON поле",
          "JSON field":"JSON поле","CSS значение":"CSS значение","CSS value":"CSS значение",
          "Переименовать":"Переименовать","Rename identifier":"Переименовать"}


def parse(goal):
    for name,kind in COMMANDS.items():
        if goal.startswith(name+" [") or (kind!="Переименовать" and (goal==name or goal.startswith(name+" "))):
            return kind,goal[len(name):].strip()
    return None


def transform(goal,sources):
    try:
        kind,args=parse(goal)
        suffix={"JSON поле":".json","CSS значение":".css"}.get(kind)
        if suffix and any(not name.lower().endswith(suffix) for name in sources):
            raise ValueError()
        if kind=="replace":
            pair=_load(args)
            if type(pair) is not list or len(pair)!=2 or not all(type(v) is str for v in pair) or not pair[0]:
                raise ValueError()
            old,new=pair
            result={}
            for name,text in sources.items():
                pos=text.find(old)
                if pos<0 or text.find(old,pos+1)>=0:
                    raise ValueError()
                result[name]=text.replace(old,new,1)
        else:
            result=apply(kind+" "+args,sources)
        if result==sources:
            raise ValueError()
        return result
    except (ValueError,TypeError,OverflowError,RecursionError) as e:
        raise ValueError("BAD_LOCAL_OPERATION") from e
