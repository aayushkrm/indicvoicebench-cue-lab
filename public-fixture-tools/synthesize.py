"""Optional public REST synthesis of one fixed invented reference.

No request unless the exact --send flag is supplied, no playback, and only
a validated new WAV at the caller's explicitly selected output path.
"""
from __future__ import annotations
import base64
import binascii
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import sys
import unicodedata
from fixtures import select_fixture
from transport import (FixtureError,require,validate_model,encode_payload,read_key,require_no_tls_keylog,
                       post_json,emit_report,ReportOutputError,report_output_failure,ExactParser,SYNTHESIS_ENDPOINT)

LANGUAGES=("hi-IN","bn-IN","ta-IN","te-IN","gu-IN","kn-IN","ml-IN","mr-IN","pa-IN","od-IN","en-IN")
VOICE_PATTERN=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,95}",re.ASCII)
RATE=16000
MAX_SECONDS=30
MAX_WAV_BYTES=44+RATE*2*MAX_SECONDS

def build_payload(fixture,model,voice,language):
    validate_model(model,versioned=True)
    require(isinstance(voice,str) and bool(VOICE_PATTERN.fullmatch(voice)),"Choose a supplied public voice identifier.")
    require(language in LANGUAGES,"Choose a documented language code.")
    row=select_fixture(fixture)
    return {"text":row["reference"],"model":model,"speaker":voice,"language_code":language,
            "speech_sample_rate":RATE,"output_audio_codec":"wav"}

def validate_wav(raw):
    # Local narrow subset agrees with the existing public transcription helper.
    # Never infer provider quality, convert, generate or repair samples here.
    require(isinstance(raw,bytes) and 44<len(raw)<=MAX_WAV_BYTES,"Returned WAV exceeds the local format/size limit.")
    require(raw[:4]==b"RIFF" and raw[8:12]==b"WAVE" and struct.unpack_from("<I",raw,4)[0]==len(raw)-8,
            "Returned WAV header or container size is invalid.")
    require(raw[12:16]==b"fmt " and struct.unpack_from("<I",raw,16)[0]==16 and raw[36:40]==b"data",
            "Returned WAV contains an unsupported chunk layout.")
    tag,channels,rate,byte_rate,align,bits=struct.unpack_from("<HHIIHH",raw,20)
    require((tag,channels,rate,byte_rate,align,bits)==(1,1,RATE,RATE*2,2,16),
            "Returned WAV is not canonical mono PCM16 at the selected rate.")
    n=struct.unpack_from("<I",raw,40)[0]
    require(n>0 and n%2==0 and n<=RATE*2*MAX_SECONDS and len(raw)==44+n,
            "Returned WAV sample length is invalid.")
    return raw

def decode_response(obj,key):
    audios=obj.get("audios")
    require(isinstance(audios,list) and len(audios)==1 and isinstance(audios[0],str),
            "Expected one encoded audio response.")
    # Require canonical base64 encoding without embedded whitespace or
    # incidental extra samples; bounded before allocating decoded bytes.
    encoded=audios[0]
    require(0<len(encoded)<=4*((MAX_WAV_BYTES+2)//3),"Encoded audio exceeds the local size limit.")
    try:
        raw=base64.b64decode(encoded,validate=True)
    except (ValueError,UnicodeError,binascii.Error):
        raise FixtureError("Returned audio encoding is invalid.") from None
    require(base64.b64encode(raw).decode("ascii")==encoded,"Returned audio encoding is not canonical.")
    require(key.encode("ascii") not in raw,"Unexpected sensitive content in response; output withheld.")
    return validate_wav(raw)

def _same_inode(a,b):
    return (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino) and a.st_ino!=0 and b.st_ino!=0

def _owner_controlled_writable_directory(info):
    needed=stat.S_IWUSR|stat.S_IXUSR
    return (stat.S_ISDIR(info.st_mode) and info.st_uid==os.getuid()
            and (info.st_mode & 0o022)==0 and (info.st_mode & needed)==needed)

class ExclusiveOutput:
    """Hold the caller's selected private directory; publish a complete file exclusively.

    POSIX directory descriptor and hardlink support are local safety requirements.
    Never replace an existing name. No automatic directory creation.
    """
    def __init__(self,path):
        # Check directory-indicating syntax before Path normalization.
        try:raw_path=os.fspath(path)
        except TypeError:raise FixtureError("Choose a new WAV output path.") from None
        require(isinstance(raw_path,str) and bool(raw_path),"Choose a new WAV output path.")
        syntax=raw_path.replace(os.altsep,os.sep) if os.altsep else raw_path
        require(syntax.rsplit(os.sep,1)[-1] not in ("",".",".."),
                "Choose a new WAV file, not directory-indicating path syntax.")
        self.path=Path(raw_path)
        self.fd=None
        self.initial=None
        self.name=self.path.name
    def __enter__(self):
        require(self.path.suffix.lower()==".wav" and self.name not in (".","..") and
                all(unicodedata.category(c) not in {"Cc","Cf","Cs","Zl","Zp"} for c in str(self.path)),
                "Choose a new .wav output path.")
        require(hasattr(os,"getuid") and all(f in os.supports_dir_fd for f in (os.open,os.stat,os.link,os.unlink,os.access)) and
                os.stat in os.supports_follow_symlinks and os.link in os.supports_follow_symlinks and
                hasattr(os,"O_DIRECTORY"),"This helper needs local POSIX directory-descriptor support.")
        try:
            p=self.path.parent
            selected=os.lstat(p)
            require(_owner_controlled_writable_directory(selected),
                    "Choose an existing owner-controlled, writable and searchable non-symlink output directory.")
            self.fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_CLOEXEC",0))
            self.initial=os.fstat(self.fd)
            require(_same_inode(selected,self.initial),"The selected output directory changed.")
            self._check_parent()
            self._require_absent()
            return self
        except OSError:
            self.close()
            raise FixtureError("Cannot safely use the selected output path.") from None
        except FixtureError:
            self.close()
            raise
    def _check_parent(self):
        p=os.lstat(self.path.parent);now=os.fstat(self.fd)
        require(stat.S_ISDIR(p.st_mode) and _same_inode(p,self.initial) and _same_inode(now,self.initial),
                "The selected output directory changed.")
        require(_owner_controlled_writable_directory(now) and
                os.access(".",os.W_OK|os.X_OK,dir_fd=self.fd,
                          effective_ids=os.access in os.supports_effective_ids),
                "The selected output directory is not writable and searchable.")
    def _require_absent(self):
        try:
            os.stat(self.name,dir_fd=self.fd,follow_symlinks=False)
        except FileNotFoundError:
            return
        raise FixtureError("The chosen output already exists; choose a new filename.")
    def close(self):
        if self.fd is not None:
            try:os.close(self.fd)
            except OSError:raise FixtureError("Could not close the selected output directory safely.") from None
            finally:self.fd=None
    def __exit__(self,*args):
        self.close()
    def save(self,raw):
        """Write to an exclusive random temporary name, then hardlink atomically."""
        validate_wav(raw)
        require(self.fd is not None,"Output directory must be validated first.")
        temp_name=".cue-fixture-"+secrets.token_hex(16)+".tmp"
        created=False;identity=None;published=False
        try:
            self._check_parent()
            self._require_absent()
            flags=os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_CLOEXEC",0)
            f=os.open(temp_name,flags,0o600,dir_fd=self.fd)
            created=True
            try:
                identity=os.fstat(f)
                with os.fdopen(f,"wb",closefd=False)as stream:
                    stream.write(raw)
                    stream.flush()
                    os.fsync(f)
                require(os.fstat(f).st_size==len(raw),"Could not save the complete returned WAV.")
            finally:
                os.close(f)
            self._check_parent()
            current=os.stat(temp_name,dir_fd=self.fd,follow_symlinks=False)
            require(stat.S_ISREG(current.st_mode) and _same_inode(current,identity) and current.st_size==len(raw),
                    "The temporary output changed before publication.")
            # Atomic exclusive link: fails if target now exists (including a
            # symlink). No overwrite or non-atomic rename fallback.
            os.link(temp_name,self.name,src_dir_fd=self.fd,dst_dir_fd=self.fd,follow_symlinks=False)
            published=True
        except OSError:
            raise FixtureError("Could not save the new WAV; no existing output was replaced.") from None
        finally:
            if created:
                try:
                    current=os.stat(temp_name,dir_fd=self.fd,follow_symlinks=False)
                    require(identity is not None and _same_inode(current,identity),
                            "Temporary output identity changed; cleanup withheld.")
                    os.unlink(temp_name,dir_fd=self.fd)
                except OSError:
                    # A cleanup failure must not trigger a second service call.
                    # It is possible the owner-controlled directory contains a
                    # temporary name, or already contains the complete output.
                    raise FixtureError("Output cleanup could not be confirmed; check the selected directory before retrying.") from None
        require(published,"Could not publish the new WAV.")

def main(argv=None,*,key_reader=None,connection_factory=None,out=None,err=None):
    out=sys.stdout if out is None else out;err=sys.stderr if err is None else err
    parser=ExactParser(description=__doc__)
    parser.add_argument("--fixture",required=True,help="Fixed public authored reference ID from fixtures.py.")
    parser.add_argument("--model",required=True,help="Explicit public versioned synthesis model.")
    parser.add_argument("--voice",required=True,help="Public voice/speaker supported by the supplied model.")
    parser.add_argument("--language",required=True,choices=LANGUAGES,help="Public language code; choose en-IN for the English fixtures.")
    parser.add_argument("--output",required=True,help="New WAV path in an owner-controlled existing directory.")
    parser.add_argument("--send",action="store_true",help="Authorize exactly one request and creation of the selected new output.")
    args=parser.parse_args(argv)
    try:
        payload=build_payload(args.fixture,args.model,args.voice,args.language)
        encode_payload(payload)
        with ExclusiveOutput(args.output)as destination:
            if not args.send:
                emit_report({"status":"local_preview_no_request","fixture":args.fixture,"authored_reference":payload["text"],
                            "language":args.language,"format":"WAV at 16000 Hz","output_available":True,
                            "scope":"No key read or file created."},out)
                return 0
            require_no_tls_keylog()
            key=read_key(key_reader)
            obj=post_json(SYNTHESIS_ENDPOINT,payload,key,connection_factory=connection_factory)
            raw=decode_response(obj,key)
            result={"status":"saved_new_wav","fixture":args.fixture,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),
                    "format":"canonical mono PCM16 16000 Hz WAV","scope":"One authored reference; no playback or quality assessment."}
            # Check exactly what stdout would contain before writing.
            import json
            require(key not in json.dumps(result,ensure_ascii=True,allow_nan=False,sort_keys=True),
                    "Unexpected sensitive result text; output withheld.")
            destination.save(raw)
            emit_report(result,out,key)
        return 0
    except FixtureError as e:
        print(str(e),file=err)
        return 2
    except ReportOutputError:
        return report_output_failure(err,inspect_output=args.send)

if __name__=="__main__":raise SystemExit(main())
