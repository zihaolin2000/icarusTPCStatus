// Per-channel waveform statistics (RMS, max amplitude) from decoded ICARUS TPC RawDigits.
// Usage: wvf_stats <output.root> <decoded_art_file> [more files...]
#include "gallery/Event.h"
#include "gallery/Handle.h"
#include "canvas/Utilities/InputTag.h"
#include "lardataobj/RawData/RawDigit.h"
#include "lardataobj/RawData/raw.h"

#include "TFile.h"
#include "TTree.h"

#include <algorithm>
#include <cmath>
#include <iostream>
#include <string>
#include <vector>

int main(int argc, char** argv)
{
  if (argc < 3) {
    std::cerr << "Usage: " << argv[0] << " <output.root> <input files...>\n";
    return 1;
  }
  std::vector<std::string> files(argv + 2, argv + argc);

  const std::vector<std::string> tpcs = {"EE", "EW", "WE", "WW"};

  TFile out(argv[1], "RECREATE");
  TTree tree("wvf", "Per-channel waveform statistics");
  int run, subrun, event, tpc, raw, channel, nticks, tickMax, tickMin;
  float mean, rms, rmsTrunc, maxADC, minADC, maxAbs;
  tree.Branch("run", &run);
  tree.Branch("subrun", &subrun);
  tree.Branch("event", &event);
  tree.Branch("tpc", &tpc);          // 0=EE 1=EW 2=WE 3=WW
  tree.Branch("raw", &raw);          // 1 = pedestal-subtracted only, 0 = coherent-noise filtered
  tree.Branch("channel", &channel);
  tree.Branch("nticks", &nticks);
  tree.Branch("mean", &mean);
  tree.Branch("rms", &rms);          // RMS about the waveform mean, all ticks
  tree.Branch("rmsTrunc", &rmsTrunc); // RMS after removing |x - median| > 3 sigma (sigma from MAD)
  tree.Branch("maxADC", &maxADC);    // relative to the waveform median
  tree.Branch("minADC", &minADC);
  tree.Branch("maxAbs", &maxAbs);
  tree.Branch("tickMax", &tickMax);
  tree.Branch("tickMin", &tickMin);

  std::vector<short> adc;
  std::vector<float> tmp;
  for (gallery::Event ev(files); !ev.atEnd(); ev.next()) {
    auto const& aux = ev.eventAuxiliary();
    run = aux.run();
    subrun = aux.subRun();
    event = aux.event();
    for (int t = 0; t < (int)tpcs.size(); ++t) {
      for (int r = 0; r < 2; ++r) {
        art::InputTag tag("daqTPCROI", "PHYSCRATEDATATPC" + tpcs[t] + (r ? "RAW" : ""));
        gallery::Handle<std::vector<raw::RawDigit>> h;
        if (!ev.getByLabel(tag, h)) {
          std::cerr << "Missing " << tag << " in event " << event << "\n";
          continue;
        }
        tpc = t;
        raw = r;
        for (auto const& d : *h) {
          adc.resize(d.Samples());
          raw::Uncompress(d.ADCs(), adc, d.GetPedestal(), d.Compression());
          nticks = adc.size();
          channel = d.Channel();
          if (nticks == 0) continue;

          double sum = 0, sum2 = 0;
          for (short a : adc) { sum += a; sum2 += double(a) * a; }
          mean = sum / nticks;
          rms = std::sqrt(std::max(0.0, sum2 / nticks - double(mean) * mean));

          tmp.assign(adc.begin(), adc.end());
          std::nth_element(tmp.begin(), tmp.begin() + nticks / 2, tmp.end());
          float median = tmp[nticks / 2];
          for (auto& x : tmp) x = std::fabs(x - median);
          std::nth_element(tmp.begin(), tmp.begin() + nticks / 2, tmp.end());
          float cut = 3.f * 1.4826f * tmp[nticks / 2];
          double s = 0, s2 = 0;
          int n = 0;
          for (short a : adc) {
            if (std::fabs(a - median) > cut) continue;
            s += a; s2 += double(a) * a; ++n;
          }
          rmsTrunc = n ? std::sqrt(std::max(0.0, s2 / n - (s / n) * (s / n))) : 0.f;

          auto [mn, mx] = std::minmax_element(adc.begin(), adc.end());
          tickMax = mx - adc.begin();
          tickMin = mn - adc.begin();
          maxADC = *mx - median;
          minADC = *mn - median;
          maxAbs = std::max(std::fabs(maxADC), std::fabs(minADC));
          tree.Fill();
        }
      }
    }
    std::cout << "Processed run " << run << " event " << event << std::endl;
  }
  out.Write();
  return 0;
}
