void boom() {
    boom(); // no base case -> stack overflow -> segfault on many systems
}
int main() {
    boom();
    return 0;
}
