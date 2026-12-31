# Fastapi Better Logger

Install with `pip install fastapi-better-logger`. The historical
`fastapi-better-logger[standard]` extra is still accepted and installs
the same dependencies as the default package.

`AwsFormatter` and `AwsAccessFormatter` always return compact Unicode JSON
strings using Python's standard library, even if orjson is installed separately.
Non-finite numbers become JSON null. The default serializer uses the formatter's
`datefmt` for dates and datetimes. With the default format, timezone-aware datetimes
use ISO format to preserve their offset. Times use ISO format. UUIDs become
strings, enums use their values, and dataclasses include public fields except
those marked `repr=False`. Other objects use `repr`.

Use `json_serialize_default` to override conversion of non-JSON types, including
dates and dataclasses. Only include safe values in logged messages and attributes;
the callback does not filter ordinary strings or dictionaries.
