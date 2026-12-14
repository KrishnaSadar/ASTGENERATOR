int main() {
    char* s = (char*)"hi"; // string literal in read-only segment
    s[0] = 'H';            // write -> segfault/access violation
    return 0;
}
