#include "copperhead_rdf/physics.hpp"
#include <algorithm>
#include <cmath>
#include <numeric>
#include <stdexcept>

namespace copperhead::rdf {
double delta_phi(double a, double b) {
  constexpr double pi = 3.14159265358979323846;
  double d = std::fmod(a - b + pi, 2 * pi);
  if (d < 0) d += 2 * pi;
  return std::abs(d - pi);
}
double delta_r(const P4 &a, const P4 &b) { return std::hypot(a.eta-b.eta, delta_phi(a.phi,b.phi)); }
Pair sum(const P4 &a, const P4 &b) {
  const auto energy = [](const P4 &p) {return std::sqrt(std::pow(p.pt*std::cosh(p.eta),2)+p.mass*p.mass);};
  double x=a.pt*std::cos(a.phi)+b.pt*std::cos(b.phi);
  double y=a.pt*std::sin(a.phi)+b.pt*std::sin(b.phi);
  double z=a.pt*std::sinh(a.eta)+b.pt*std::sinh(b.eta), e=energy(a)+energy(b);
  double pt=std::hypot(x,y);
  return {{pt, std::asinh(z/pt), std::atan2(y,x), std::sqrt(e*e-x*x-y*y-z*z)}, .5*std::log((e+z)/(e-z))};
}
double rounded_eta(double x) { return std::nearbyint(x*1.e4)/1.e4; }
bool mass_region(double m, const std::string &r) {
  bool z=m>=70 && m<110, h=m>=115 && m<135, sb=(m>=110 && m<115)||(m>=135 && m<150);
  if(r=="z-peak") return z;
  if(r=="h-peak") return h;
  if(r=="h-sidebands") return sb;
  if(r=="signal") return h||sb;
  if(r=="full") return z||h||sb;
  throw std::invalid_argument("Unknown mass region: "+r);
}
bool eta_region(int n, double e1, double e2, const std::string &r) {
  if(r=="all") return true;
  double a=rounded_eta(std::abs(e1)), b=rounded_eta(std::abs(e2));
  bool c1=a<=2.5,c2=b<=2.5,h1=a>2.5&&a<=3,h2=b>2.5&&b<=3,f1=a>3,f2=b>3;
  if(r=="single_central") return n==1&&c1;
  if(r=="single_fwd25") return n==1&&a>2.5;
  if(r=="single_he") return n==1&&h1;
  if(r=="single_fwd30") return n==1&&f1;
  bool pass;
  if(r=="jj_both_central") pass=c1&&c2;
  else if(r=="jj_non_central") pass=!(c1&&c2);
  else if(r=="jj_one_fwd25_one_central") pass=(a>2.5&&c2)||(b>2.5&&c1);
  else if(r=="jj_one_he_one_central") pass=(h1&&c2)||(h2&&c1);
  else if(r=="jj_one_fwd30_one_central") pass=(f1&&c2)||(f2&&c1);
  else if(r=="jj_both_fwd25") pass=a>2.5&&b>2.5;
  else if(r=="jj_both_he") pass=h1&&h2;
  else if(r=="jj_both_fwd30") pass=f1&&f2;
  else if(r=="jj_one_he_one_fwd30") pass=(h1&&f2)||(h2&&f1);
  else throw std::invalid_argument("Unknown eta region: "+r);
  return n>=2 && pass;
}
bool production_veto(int n,int l,int m,bool vh,int fat,double met) {
  return !(l>=2||(m>=1&&n>=2)) && (!vh||(fat==0&&met<150));
}
bool vbf_tag(double m,double d,double p) {return m>400&&rounded_eta(d)>2.5&&p>35;}
double product(const std::vector<double> &v) {return std::accumulate(v.begin(),v.end(),1.,std::multiplies<double>());}
double replace_weight(const std::vector<double> &v,unsigned index,double shifted) {
  if(index>=v.size()) throw std::out_of_range("Weight component index");
  double result=1.; for(unsigned i=0;i<v.size();++i) result*= i==index ? shifted : v[i]; return result;
}
std::vector<unsigned> select_muons(const std::vector<P4> &v,const std::vector<double> &iso,
 const std::vector<bool> &id,const std::vector<bool> &global,const std::vector<bool> &tracker,const MuonCuts &c) {
  if(v.size()!=iso.size()||v.size()!=id.size()||v.size()!=global.size()||v.size()!=tracker.size())
    throw std::invalid_argument("Muon collection lengths differ");
  std::vector<unsigned> result;
  for(unsigned i=0;i<v.size();++i) if(v[i].pt>c.pt&&std::abs(v[i].eta)<c.eta&&iso[i]<c.iso&&id[i]&&(global[i]||tracker[i])) result.push_back(i);
  std::stable_sort(result.begin(),result.end(),[&](unsigned a,unsigned b){return v[a].pt>v[b].pt;});
  return result;
}
}
