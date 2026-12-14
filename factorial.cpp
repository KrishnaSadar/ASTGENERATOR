int main() {
    volatile int* p = (int*)0; // nullptr
    return *p;                 // read at address 0 -> segfault
}
