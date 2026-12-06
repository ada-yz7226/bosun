from teu_utils import to_teu

FLEET = [(120, 20), (300, 40), (40, 45)]

def fleet_teu(fleet=FLEET):
    return sum(to_teu(n, s) for n, s in fleet)

if __name__ == "__main__":
    print(fleet_teu())
