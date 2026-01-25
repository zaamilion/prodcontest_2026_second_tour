import os


def count(cur="./"):

    local = os.listdir(cur)

    c = 0
    for file in local:
        try:
            c += count(cur + file + "/")
        except:
            pass

        try:
            if file[-3:] == ".py":
                c += len(open(cur + file).readlines())
        except:
            pass
    return c


print(count())
