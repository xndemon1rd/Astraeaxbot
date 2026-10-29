#
# Copyright (c) 2026 Team Aqua. All rights reserved.
#
# This file is proprietary. See the LICENSE file in the project root.


class AssistantErr(Exception):
    def __init__(self, errr: str):
        super().__init__(errr)
