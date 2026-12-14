int main(){
    int a=9,b=7;
    int c=a+b;
    return 0;
}
/*
 for clang JSON
 python cpp_ast_extractor.py a.cpp --clang-bin "C:\Program Files\LLVM\bin\clang++.exe" -o ast.json


 for Clang Txt
 python cpp_ast_extractor.py a.cpp --format text --clang-bin "C:\Program Files\LLVM\bin\clang++.exe" -o ast.txt

    for libang
 python cpp_ast_extractor.py a.cpp --use-libclang --libclang-file "C:\Program Files\LLVM\bin\libclang.dll" -o ast.json

*/