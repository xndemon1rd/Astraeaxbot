#
# Copyright (C) 2021-2022 by TeamYukki, <  >.
#
# This file is part of <  > project,
# and is released under the "GNU v3.0 License Agreement".
# Please see <  >
#
# All rights reserved.


class AssistantErr(Exception):
    def __init__(self, errr: str):
        super().__init__(errr)
