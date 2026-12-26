"""Small local profile thumbnails. Do not retain source paths or metadata."""
import base64
from io import BytesIO
from pathlib import Path

SIZE=112
MAX_BYTES=16*1024*1024
MAX_PIXELS=20_000_000
PREFIX="png:"


def load(path):
    from PIL import Image,ImageDraw,ImageOps
    try:
        path=Path(path)
        if not path.is_file() or path.stat().st_size>MAX_BYTES:
            raise ValueError()
        with path.open("rb") as stream:
            raw=stream.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError()
        with Image.open(BytesIO(raw),formats=("JPEG","PNG","WEBP")) as source:
            if source.width*source.height>MAX_PIXELS or getattr(source,"is_animated",False):
                raise ValueError()
            source.draft("RGB",(SIZE*2,SIZE*2))
            im=ImageOps.fit(ImageOps.exif_transpose(source).convert("RGBA"),
                            (SIZE,SIZE),method=Image.Resampling.LANCZOS)
        mask=Image.new("L",im.size)
        ImageDraw.Draw(mask).ellipse((0,0,SIZE-1,SIZE-1),fill=255)
        thumb=Image.new("RGBA",im.size)
        thumb.paste(im,(0,0),mask)
        output=BytesIO()
        thumb.save(output,"PNG")
        return PREFIX+base64.b64encode(output.getvalue()).decode("ascii")
    except (OSError,ValueError,SyntaxError,Image.DecompressionBombError) as exc:
        raise ValueError("INVALID_AVATAR") from exc


def decode(token):
    from PIL import Image
    if not isinstance(token,str) or not token.startswith(PREFIX) or len(token)>72000:
        raise ValueError("INVALID_AVATAR")
    try:
        raw=base64.b64decode(token[len(PREFIX):],validate=True)
        with Image.open(BytesIO(raw),formats=("PNG",)) as image:
            if image.size!=(SIZE,SIZE) or image.mode!="RGBA" or image.is_animated:
                raise ValueError()
            return image.copy()
    except (OSError,ValueError,SyntaxError,Image.DecompressionBombError) as exc:
        raise ValueError("INVALID_AVATAR") from exc


def photo(widget,token,size):
    from PIL import Image,ImageTk
    image=decode(token).resize((size,size),Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(image,master=widget)
