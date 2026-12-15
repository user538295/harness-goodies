import sys

from inventory.stock import load_stock, low_items, total_items


def main():
    stock = load_stock(sys.argv[1])
    print("total", total_items(stock))
    for name in low_items(stock, int(sys.argv[2])):
        print("low", name)


if __name__ == "__main__":
    main()
