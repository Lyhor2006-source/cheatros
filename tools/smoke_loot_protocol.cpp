#include "LootProtocol.h"
#include <cassert>
#include <iostream>
int main() {
    IosUIBridge::LootEntry row; bool catalog=false;
    assert(LootProtocol::Parse("C\t0\t1002\tAKM",row,catalog) && catalog && row.id==1002);
    assert(LootProtocol::Parse("L\t1\t1102\t0.5\t0.2\t15\t40\t7.62mm",row,catalog) && !catalog && row.count==40);
    for (const auto* text : {"C\t3\t1002\tAKM", "C\t0\t-1\tBad", "L\t0\t1002\t2\t0\t15\t1\tAKM",
         "L\t0\t1002\tnan\t0\t15\t1\tAKM", "L\t0\t1002\t0\t0\t15\t0\tAKM", "C\t0\t1002\t", "C\t0\t1002\tAKM\tforged"})
        assert(!LootProtocol::Parse(text,row,catalog));
    assert(!LootProtocol::Parse("C\t0\t1002\t"+std::string(600,'a'),row,catalog));
    std::cout << "loot protocol: native fields, category/id/coordinate/count validation and malformed input rejection passed\n";
}
