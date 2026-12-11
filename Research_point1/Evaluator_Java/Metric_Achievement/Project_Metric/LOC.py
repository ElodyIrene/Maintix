import os
import re


def LOC(file_path):
    os.chdir(file_path)
    loc_count = os.popen('cloc .').read()

    java_loc = 0

    # 按行解析
    for line in loc_count.split("\n"):
        if line.strip().startswith("Java"):
            parts = re.sub(r"\s+", " ", line.strip()).split(" ")
            java_loc = int(parts[-1])
            break

    return int(java_loc)


# LOC('C:/Users/22503/Desktop/ASE/input_pro')