int main() {
    volatile int* p = (int*)1; // almost certainly unmapped / protected
    *p = 42;                   // write -> segfault/access violation
    return 0;
}
