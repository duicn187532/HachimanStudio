export interface AddMasterform {
    id: string,
    name: string,
    branchCode: string,
}

export interface StarForm {
    masterId: string,
    score: number,
    type: string,
    date: Date,
    remarks: string,
}

export interface Master {
    id: string,
    name: string,
    branchCode: string
}

export interface StarData {
  masterId: string,
  score: number,
  type: string,
  date: Date,
  remarks: string,
  valid?: boolean;
}

import attendImg from "../assets/attend.png";
import interactImg from "../assets/interact.png";
import casesImg from "../assets/cases.png";
import testImg from "../assets/test.png";
import surveyImg from "../assets/survey.png";
import others from "../assets/others.png"
import attendIcon from "../assets/A.png"
import interactIcon from "../assets/I.png"
import casesIcon from "../assets/C.png"
import testIcon from "../assets/T.png"
import surveyIcon from "../assets/S.png"
import otherIcon from "../assets/O.png"

export const StarType: Record<string, Record<string, any>> = {
  "1": { name: "出席紀錄", img: attendImg, icon: attendIcon},
  "2": { name: "課程互動", img: interactImg, icon: interactIcon},
  "3": { name: "成功案例", img: casesImg, icon: casesIcon},
  "4": { name: "課後作業/測驗", img: testImg, icon: testIcon},
  "5": { name: "問卷回饋", img: surveyImg, icon: surveyIcon},
  "6" : {name: "其他", img: others, icon: otherIcon},
}
// 定義等級資訊
export interface LevelInfo {
  level: string;
  threshold: number; // 當前級距的範圍大小
  min: number; // 當前級距的起始分數
  bgColor: string;
  badge: string;
  fontColor: string;
}

export interface ClassData {
  _id: string;
  date: string;      // mm/dd/yyyy
  startTime: string; // hh:mm
  endTime: string;   // hh:mm
  name: string;      // 課程名稱
  type: string;      // 課程型態
  remarks?: string;
}

export interface CombinedResponse {
  master: Master | null;
  stars: StarData[];
  classes: ClassData[];
}


export const classType: Record<string, { name: string; img: string }> = {
  "1": { name: "線上", img: "" },
  "2": { name: "影片", img: "" },
  "3": { name: "實體", img: "" },
};

export interface InitInfo {
    surveyUrl: string,
    surveyStartDay: string,
  }