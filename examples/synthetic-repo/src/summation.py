def compensated_sum(values):
    total=0.0
    c=0.0
    for value in values:
        y=value-c
        t=total+y
        c=(t-total)-y
        total=t
    return total
