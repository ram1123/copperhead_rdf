#include "copperhead_rdf/physics.hpp"
#include <cmath>
#include <stdexcept>
using namespace copperhead::rdf;
void check(bool pass) { if(!pass) throw std::runtime_error("physics contract failed"); }
int main() {
  check(mass_region(115,"h-peak")&&!mass_region(135,"h-peak"));
  check(mass_region(135,"h-sidebands")&&!mass_region(150,"h-sidebands"));
  check(eta_region(2,2.50000004,-2.5,"jj_both_central"));
  check(!eta_region(1,0,0,"jj_non_central"));
  check(eta_region(2,2.8,3.1,"jj_one_he_one_fwd30"));
  check(!vbf_tag(400,3,40)&&!vbf_tag(500,2.50000004,40)&&vbf_tag(500,2.6,40));
  check(production_veto(1,1,1,false,0,0)&&!production_veto(2,1,1,false,0,0));
  check(!production_veto(2,0,0,true,0,150));
  check(replace_weight({0,2,3},0,4)==24&&replace_weight({0,2,3},1,4)==0);
  auto pair=sum({60,0,0,0},{60,0,3.141592653589793,0});
  check(std::abs(pair.p4.mass-120)<1.e-10);
  auto indices=select_muons({{20,0,0,.105},{30,0,0,.105},{40,0,0,.105}}, {.1,.1,.25},{true,true,true},{true,true,true},{false,false,false},{});
  check(indices.size()==1&&indices[0]==1);
}
