int main() {
    int* p = new int[1];
    volatile int* q = p + 100000000; // far past the allocation
    int v = *q;                      // read from unmapped memory -> segfault
    delete[] p;
    return v;
}
