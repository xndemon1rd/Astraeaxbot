"""Smart music cache: MongoDB metadata + private Telegram storage channels.

The package is dependency-light on purpose (no pyrogram / motor imports at
module level) so the logic can be unit-tested with plain fakes.  Astraea
glue lives in ``smartcache.runtime``.
"""
